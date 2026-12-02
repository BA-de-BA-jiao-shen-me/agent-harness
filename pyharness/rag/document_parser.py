from __future__ import annotations

import csv
import io
import json
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class DocumentParseError(ValueError):
    """Raised when a document cannot be parsed, is unsupported, or contains no extractable text."""


class ParsedDocument(BaseModel):
    filename: str
    format: str
    markdown_content: str
    char_count: int
    page_or_sheet_count: int = 1
    warnings: list[str] = Field(default_factory=list)


_HEADING_STYLE_RE = re.compile(r"^(?:heading\s*|标题\s*|h)?([1-6])$", re.IGNORECASE)
_MARKDOWN_HEADING_RE = re.compile(r"(?m)^\s*#{1,6}\s+\S")
_CELL_REF_RE = re.compile(r"^([A-Za-z]+)\d+$")
_SHEET_NUM_RE = re.compile(r"sheet(\d+)\.xml$", re.IGNORECASE)
_XML_DANGEROUS_DECL_RE = re.compile(rb"<!(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


def _local_name(tag: str) -> str:
    """Strip XML namespace URI from an ElementTree tag name."""
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _get_attr(elem: ET.Element, name: str) -> str | None:
    """Lookup an XML attribute by local name regardless of namespace prefix."""
    val = elem.attrib.get(name)
    if val is not None:
        return val
    suffix = f"}}{name}"
    for k, v in elem.attrib.items():
        if k.endswith(suffix):
            return v
    return None


def _heading_level_from_style(style_val: str | None) -> int | None:
    """Map Word paragraph style IDs/names (EN/CN/numeric) to Markdown heading levels 1..6."""
    if not style_val:
        return None
    cleaned = style_val.strip()
    if not cleaned:
        return None
    lower = cleaned.lower()
    if lower in {"title", "标题"}:
        return 1
    if lower in {"subtitle", "副标题"}:
        return 2
    m = _HEADING_STYLE_RE.match(cleaned)
    if m:
        return int(m.group(1))
    return None


def _extract_spreadsheet_text(container: ET.Element) -> str:
    """Extract visible text from OOXML SpreadsheetML `<si>` or `<is>` nodes, ignoring `<rPh>`."""
    parts: list[str] = []
    for child in container:
        local = _local_name(child.tag)
        if local == "t" and child.text:
            parts.append(child.text)
        elif local == "r":
            for sub in child:
                if _local_name(sub.tag) == "t" and sub.text:
                    parts.append(sub.text)
    return "".join(parts)


class DocumentParser:
    """
    Production-grade, zero-heavy-dependency enterprise document parser.

    Uses Python 3.11 standard library (`zipfile`, `xml.etree.ElementTree`, `csv`, `json`, `io`, `pathlib`)
    for Markdown, plain text, CSV, JSON, DOCX, and XLSX, plus optional lazy `pypdf` for PDFs.
    Hardened against zip bombs, XML DTD/ENTITY payloads, sparse XLSX column explosion,
    shared-string multiplication bombs, recursive DOCX SDT bombs, and binary mojibake.
    """

    SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
        {".md", ".markdown", ".txt", ".log", ".csv", ".json", ".docx", ".xlsx", ".pdf"}
    )
    MAX_INPUT_BYTES: int = 16 * 1024 * 1024  # 16 MB raw input guard
    MAX_ZIP_XML_BYTES: int = 20 * 1024 * 1024  # 20 MB zip-bomb guard
    MAX_ZIP_ENTRIES: int = 2000  # zip entry flood guard
    MAX_XLSX_COL_INDEX: int = 16384  # Excel XFD max column count (0-based 0..16383)
    MAX_XLSX_ACTIVE_COLS: int = 256  # max rendered active non-empty columns per sheet
    MAX_ROWS_PER_TABLE: int = 20_000  # max rows per CSV/JSON/DOCX/XLSX table
    MAX_OUTPUT_CHARS: int = 2_000_000  # 2M char output amplification guard
    MAX_DOCX_NESTING_DEPTH: int = 64  # max recursive SDT nesting depth

    @staticmethod
    def _decode_text(data: bytes) -> str:
        """
        Decode raw text bytes cleanly:
        - Detect UTF-32 / UTF-16 BOMs first.
        - Reject binary files containing null bytes (`\\x00`).
        - Try UTF-8-sig, UTF-8, GB18030, and CP1252 (no silent Latin-1 mojibake).
        """
        if data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
            try:
                return data.decode("utf-32")
            except UnicodeDecodeError as exc:
                raise DocumentParseError(f"Invalid UTF-32 text content: {exc}") from exc

        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            try:
                return data.decode("utf-16")
            except UnicodeDecodeError as exc:
                raise DocumentParseError(f"Invalid UTF-16 text content: {exc}") from exc

        if b"\x00" in data:
            raise DocumentParseError(
                "Binary content containing null bytes cannot be decoded as plain text."
            )

        for encoding in ("utf-8-sig", "utf-8", "gb18030", "cp1252"):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise DocumentParseError(
            "Unable to decode document text with supported encodings (UTF-8/UTF-16/GB18030/CP1252)."
        )

    @classmethod
    def _rows_to_markdown_table(cls, rows: list[list[str]]) -> str:
        """Convert 2D cell rows into a valid, column-normalized GFM pipe table."""
        cleaned_rows: list[list[str]] = []
        for row in rows[: cls.MAX_ROWS_PER_TABLE]:
            cleaned = [
                re.sub(r"\s*\r?\n\s*", " ", str(cell)).strip().replace("|", r"\|")
                for cell in row
            ]
            if any(cleaned):
                cleaned_rows.append(cleaned)

        if not cleaned_rows:
            return ""

        col_count = max(len(r) for r in cleaned_rows)
        if col_count == 0:
            return ""

        normalized = [r + [""] * (col_count - len(r)) for r in cleaned_rows]
        header = "| " + " | ".join(normalized[0]) + " |"
        separator = "| " + " | ".join(["---"] * col_count) + " |"
        body_lines = ["| " + " | ".join(r) + " |" for r in normalized[1:]]
        return "\n".join([header, separator, *body_lines])

    @classmethod
    def _col_ref_to_index(cls, cell_ref: str | None) -> int | None:
        """Convert an Excel A1-style cell coordinate (e.g. 'AA12') into a 0-based column index."""
        if not cell_ref:
            return None
        m = _CELL_REF_RE.match(cell_ref.strip())
        if not m:
            return None
        letters = m.group(1).upper()
        if len(letters) > 6:
            # Guaranteed far beyond Excel's XFD (3 letters, max 16384 columns)
            raise DocumentParseError(
                f"XLSX cell column reference '{cell_ref}' exceeds maximum allowed column index ({cls.MAX_XLSX_COL_INDEX})."
            )
        col = 0
        for ch in letters:
            col = col * 26 + (ord(ch) - ord("A") + 1)
        return col - 1

    @classmethod
    def _validate_zip_entry_count(cls, zf: zipfile.ZipFile, kind: str) -> set[str]:
        infos = zf.infolist()
        if len(infos) > cls.MAX_ZIP_ENTRIES:
            raise DocumentParseError(
                f"{kind} archive contains too many entries ({len(infos)} > {cls.MAX_ZIP_ENTRIES})."
            )
        return {info.filename for info in infos}

    @classmethod
    def _read_zip_member_safe(
        cls,
        zf: zipfile.ZipFile,
        member_name: str,
        *,
        max_bytes: int | None = None,
    ) -> bytes:
        """Read a zip member while enforcing `MAX_ZIP_XML_BYTES` both before and during decompression."""
        limit = cls.MAX_ZIP_XML_BYTES if max_bytes is None else max_bytes
        try:
            info = zf.getinfo(member_name)
        except KeyError as exc:
            raise DocumentParseError(f"Missing expected archive member '{member_name}'.") from exc

        if info.file_size > limit:
            raise DocumentParseError(
                f"Archive member '{member_name}' exceeds maximum allowed XML size "
                f"({info.file_size} > {cls.MAX_ZIP_XML_BYTES} bytes)."
            )

        try:
            with zf.open(info, "r") as stream:
                raw = stream.read(limit + 1)
        except Exception as exc:
            raise DocumentParseError(f"Failed to read archive member '{member_name}': {exc}") from exc

        if len(raw) > limit:
            raise DocumentParseError(
                f"Archive member '{member_name}' exceeded maximum allowed XML size "
                f"({cls.MAX_ZIP_XML_BYTES} bytes) during decompression."
            )
        return raw

    @classmethod
    def _parse_xml_bytes(cls, raw: bytes, label: str) -> ET.Element:
        if _XML_DANGEROUS_DECL_RE.search(raw) or _XML_DANGEROUS_DECL_RE.search(
            raw.replace(b"\x00", b"")
        ):
            raise DocumentParseError(
                f"Disallowed XML DOCTYPE/ENTITY declaration detected in '{label}'."
            )
        try:
            return ET.fromstring(raw)
        except ET.ParseError as exc:
            raise DocumentParseError(f"Malformed XML in '{label}': {exc}") from exc

    @classmethod
    def _parse_markdown(cls, data: bytes) -> tuple[str, int, list[str]]:
        text = cls._decode_text(data).replace("\r\n", "\n").replace("\r", "\n").strip()
        if len(text) > cls.MAX_OUTPUT_CHARS:
            raise DocumentParseError(
                f"Markdown document exceeds maximum output size ({cls.MAX_OUTPUT_CHARS} characters)."
            )
        return text, 1, []

    @classmethod
    def _parse_text(cls, data: bytes, stem: str) -> tuple[str, int, list[str]]:
        text = cls._decode_text(data).replace("\r\n", "\n").replace("\r", "\n").strip()
        if not text:
            raise DocumentParseError("Document contains no extractable text.")
        if not _MARKDOWN_HEADING_RE.search(text):
            text = f"# {stem}\n\n{text}"
        if len(text) > cls.MAX_OUTPUT_CHARS:
            raise DocumentParseError(
                f"Text document exceeds maximum output size ({cls.MAX_OUTPUT_CHARS} characters)."
            )
        return text, 1, []

    @classmethod
    def _parse_csv(cls, data: bytes, stem: str) -> tuple[str, int, list[str]]:
        decoded = cls._decode_text(data)
        warnings: list[str] = []
        rows: list[list[str]] = []
        cumulative_chars = 0
        try:
            reader = csv.reader(io.StringIO(decoded, newline=""))
            for row in reader:
                if len(rows) >= cls.MAX_ROWS_PER_TABLE:
                    warnings.append(
                        f"CSV table truncated at {cls.MAX_ROWS_PER_TABLE} rows."
                    )
                    break
                row_chars = sum(len(cell) + 3 for cell in row)
                cumulative_chars += row_chars
                if cumulative_chars > cls.MAX_OUTPUT_CHARS:
                    raise DocumentParseError(
                        f"CSV document output exceeded maximum allowed size ({cls.MAX_OUTPUT_CHARS} characters)."
                    )
                rows.append(row)
        except csv.Error as exc:
            raise DocumentParseError(f"Invalid CSV document: {exc}") from exc
        table_md = cls._rows_to_markdown_table(rows)
        if not table_md:
            raise DocumentParseError("Document contains no extractable text.")
        return f"# {stem}\n\n{table_md}", 1, warnings

    @classmethod
    def _parse_json(cls, data: bytes, stem: str) -> tuple[str, int, list[str]]:
        decoded = cls._decode_text(data)
        try:
            obj: Any = json.loads(decoded)
        except json.JSONDecodeError as exc:
            raise DocumentParseError(f"Invalid JSON document: {exc}") from exc

        warnings: list[str] = []
        scalars = (str, int, float, bool, type(None))
        if (
            isinstance(obj, list)
            and obj
            and all(isinstance(item, dict) and item for item in obj)
            and all(all(isinstance(v, scalars) for v in item.values()) for item in obj)
        ):
            items_to_render = obj
            if len(obj) > cls.MAX_ROWS_PER_TABLE - 1:
                items_to_render = obj[: cls.MAX_ROWS_PER_TABLE - 1]
                warnings.append(
                    f"JSON array table truncated at {cls.MAX_ROWS_PER_TABLE - 1} data rows."
                )
            columns: list[str] = []
            seen: set[str] = set()
            for item in items_to_render:
                for key in item.keys():
                    key_str = str(key)
                    if key_str not in seen:
                        seen.add(key_str)
                        columns.append(key_str)
            rows: list[list[str]] = [columns]
            cumulative_chars = sum(len(c) + 3 for c in columns)
            for item in items_to_render:
                row = ["" if item.get(col) is None else str(item.get(col)) for col in columns]
                cumulative_chars += sum(len(cell) + 3 for cell in row)
                if cumulative_chars > cls.MAX_OUTPUT_CHARS:
                    raise DocumentParseError(
                        f"JSON document output exceeded maximum allowed size ({cls.MAX_OUTPUT_CHARS} characters)."
                    )
                rows.append(row)
            table_md = cls._rows_to_markdown_table(rows)
            if table_md:
                return f"# {stem}\n\n{table_md}", 1, warnings

        formatted = json.dumps(obj, ensure_ascii=False, indent=2)
        if len(formatted) > cls.MAX_OUTPUT_CHARS:
            raise DocumentParseError(
                f"JSON document output exceeded maximum allowed size ({cls.MAX_OUTPUT_CHARS} characters)."
            )
        return f"# {stem}\n\n```json\n{formatted}\n```", 1, warnings

    @classmethod
    def _extract_docx_paragraph(
        cls,
        p_elem: ET.Element,
        style_names: dict[str, str],
    ) -> str:
        heading_level: int | None = None
        for child in p_elem:
            if _local_name(child.tag) == "pPr":
                for prop in child:
                    prop_name = _local_name(prop.tag)
                    if prop_name == "pStyle":
                        style_val = _get_attr(prop, "val")
                        heading_level = _heading_level_from_style(style_val)
                        if heading_level is None and style_val and style_val in style_names:
                            heading_level = _heading_level_from_style(style_names[style_val])
                    elif prop_name == "outlineLvl" and heading_level is None:
                        lvl_raw = _get_attr(prop, "val")
                        if lvl_raw is not None and lvl_raw.isdigit():
                            lvl_int = int(lvl_raw)
                            if 0 <= lvl_int <= 5:
                                heading_level = lvl_int + 1
                break

        parts: list[str] = []
        for node in p_elem.iter():
            local = _local_name(node.tag)
            if local == "t" and node.text:
                parts.append(node.text)
            elif local == "tab":
                parts.append("\t")
            elif local in {"br", "cr"}:
                parts.append("\n")

        text = "".join(parts).strip()
        if not text:
            return ""
        if heading_level is not None:
            single_line = re.sub(r"\s*\n\s*", " ", text).strip()
            return f"{'#' * heading_level} {single_line}"
        return text

    @classmethod
    def _extract_docx_table(cls, tbl_elem: ET.Element) -> str:
        rows: list[list[str]] = []
        for tr in tbl_elem:
            if _local_name(tr.tag) != "tr":
                continue
            if len(rows) >= cls.MAX_ROWS_PER_TABLE:
                break
            row_cells: list[str] = []
            for tc in tr:
                if _local_name(tc.tag) != "tc":
                    continue
                cell_paragraphs: list[str] = []
                for p in tc:
                    if _local_name(p.tag) != "p":
                        continue
                    parts: list[str] = []
                    for node in p.iter():
                        local = _local_name(node.tag)
                        if local == "t" and node.text:
                            parts.append(node.text)
                        elif local == "tab":
                            parts.append(" ")
                        elif local in {"br", "cr"}:
                            parts.append(" ")
                    p_txt = "".join(parts).strip()
                    if p_txt:
                        cell_paragraphs.append(p_txt)
                row_cells.append(" ".join(cell_paragraphs))
            rows.append(row_cells)
        return cls._rows_to_markdown_table(rows)

    @classmethod
    def _walk_docx_container(
        cls,
        container: ET.Element,
        style_names: dict[str, str],
        blocks: list[str],
        *,
        depth: int = 0,
        max_depth: int = 64,
        char_budget: list[int] | None = None,
    ) -> None:
        if depth > max_depth:
            raise DocumentParseError(
                f"DOCX container nesting depth exceeded maximum limit ({max_depth})."
            )
        budget = char_budget if char_budget is not None else [0]
        for child in container:
            local = _local_name(child.tag)
            if local == "p":
                p_md = cls._extract_docx_paragraph(child, style_names)
                if p_md:
                    budget[0] += len(p_md) + 2
                    if budget[0] > cls.MAX_OUTPUT_CHARS:
                        raise DocumentParseError(
                            f"DOCX output exceeded maximum allowed size ({cls.MAX_OUTPUT_CHARS} characters)."
                        )
                    blocks.append(p_md)
            elif local == "tbl":
                tbl_md = cls._extract_docx_table(child)
                if tbl_md:
                    budget[0] += len(tbl_md) + 2
                    if budget[0] > cls.MAX_OUTPUT_CHARS:
                        raise DocumentParseError(
                            f"DOCX output exceeded maximum allowed size ({cls.MAX_OUTPUT_CHARS} characters)."
                        )
                    blocks.append(tbl_md)
            elif local == "sdt":
                for sub in child:
                    if _local_name(sub.tag) == "sdtContent":
                        cls._walk_docx_container(
                            sub,
                            style_names,
                            blocks,
                            depth=depth + 1,
                            max_depth=max_depth,
                            char_budget=budget,
                        )

    @classmethod
    def _parse_docx(cls, data: bytes) -> tuple[str, int, list[str]]:
        warnings: list[str] = []
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as exc:
            raise DocumentParseError(f"Invalid DOCX archive: {exc}") from exc

        with zf:
            names = cls._validate_zip_entry_count(zf, "DOCX")
            if "word/document.xml" not in names:
                raise DocumentParseError("Invalid DOCX archive: missing 'word/document.xml'.")

            remaining = cls.MAX_ZIP_XML_BYTES
            doc_bytes = cls._read_zip_member_safe(zf, "word/document.xml", max_bytes=remaining)
            remaining -= len(doc_bytes)

            style_names: dict[str, str] = {}
            if "word/styles.xml" in names and remaining > 0:
                try:
                    styles_bytes = cls._read_zip_member_safe(
                        zf, "word/styles.xml", max_bytes=remaining
                    )
                    remaining -= len(styles_bytes)
                    styles_root = cls._parse_xml_bytes(styles_bytes, "word/styles.xml")
                    for style_el in styles_root.iter():
                        if _local_name(style_el.tag) != "style":
                            continue
                        style_id = _get_attr(style_el, "styleId")
                        if not style_id:
                            continue
                        for sub in style_el:
                            if _local_name(sub.tag) == "name":
                                s_name = _get_attr(sub, "val")
                                if s_name:
                                    style_names[style_id] = s_name
                                break
                except DocumentParseError:
                    warnings.append("Skipped optional 'word/styles.xml' due to parse or size error.")

            page_count = 1
            if "docProps/app.xml" in names and remaining > 0:
                try:
                    app_bytes = cls._read_zip_member_safe(
                        zf, "docProps/app.xml", max_bytes=remaining
                    )
                    app_root = cls._parse_xml_bytes(app_bytes, "docProps/app.xml")
                    for el in app_root.iter():
                        if _local_name(el.tag) == "Pages" and el.text and el.text.strip().isdigit():
                            page_count = max(1, int(el.text.strip()))
                            break
                except DocumentParseError:
                    pass

        root = cls._parse_xml_bytes(doc_bytes, "word/document.xml")
        body: ET.Element | None = None
        for child in root:
            if _local_name(child.tag) == "body":
                body = child
                break
        if body is None:
            raise DocumentParseError("Invalid DOCX document: missing '<w:body>'.")

        blocks: list[str] = []
        cls._walk_docx_container(
            body,
            style_names,
            blocks,
            depth=0,
            max_depth=cls.MAX_DOCX_NESTING_DEPTH,
            char_budget=[0],
        )

        if page_count == 1:
            explicit_breaks = 0
            for node in body.iter():
                local = _local_name(node.tag)
                if local == "br" and _get_attr(node, "type") == "page":
                    explicit_breaks += 1
            if explicit_breaks > 0:
                page_count = 1 + explicit_breaks

        markdown_content = "\n\n".join(blocks).strip()
        if not markdown_content:
            raise DocumentParseError("Document contains no extractable text.")
        return markdown_content, page_count, warnings

    @classmethod
    def _resolve_xlsx_sheets(
        cls,
        zf: zipfile.ZipFile,
        names: set[str],
        remaining: int,
    ) -> tuple[list[tuple[str, str]], int]:
        """Resolve ordered `(sheet_name, archive_member_path)` pairs from an XLSX archive."""
        rels_map: dict[str, str] = {}
        rels_path = "xl/_rels/workbook.xml.rels"
        if rels_path in names:
            rels_bytes = cls._read_zip_member_safe(zf, rels_path, max_bytes=remaining)
            remaining -= len(rels_bytes)
            rels_root = cls._parse_xml_bytes(rels_bytes, rels_path)
            for rel in rels_root.iter():
                if _local_name(rel.tag) != "Relationship":
                    continue
                rid = _get_attr(rel, "Id")
                target = _get_attr(rel, "Target")
                if not rid or not target:
                    continue
                target_clean = target.replace("\\", "/")
                if target_clean.startswith("/"):
                    resolved = posixpath.normpath(target_clean.lstrip("/"))
                elif target_clean.startswith("xl/"):
                    resolved = posixpath.normpath(target_clean)
                else:
                    resolved = posixpath.normpath(posixpath.join("xl", target_clean))
                rels_map[rid] = resolved

        sheets: list[tuple[str, str]] = []
        if "xl/workbook.xml" in names:
            wb_bytes = cls._read_zip_member_safe(zf, "xl/workbook.xml", max_bytes=remaining)
            remaining -= len(wb_bytes)
            wb_root = cls._parse_xml_bytes(wb_bytes, "xl/workbook.xml")
            sheet_idx = 0
            for el in wb_root.iter():
                if _local_name(el.tag) != "sheet":
                    continue
                sheet_idx += 1
                s_name = _get_attr(el, "name") or f"Sheet{sheet_idx}"
                r_id = _get_attr(el, "id")
                sheet_id = _get_attr(el, "sheetId")

                member: str | None = None
                if r_id and r_id in rels_map and rels_map[r_id] in names:
                    member = rels_map[r_id]
                elif f"xl/worksheets/sheet{sheet_idx}.xml" in names:
                    member = f"xl/worksheets/sheet{sheet_idx}.xml"
                elif sheet_id and f"xl/worksheets/sheet{sheet_id}.xml" in names:
                    member = f"xl/worksheets/sheet{sheet_id}.xml"

                if member is not None:
                    sheets.append((s_name, member))

        if not sheets:
            # Fallback: discover xl/worksheets/sheet*.xml sorted naturally by sheet number
            candidates = [
                n
                for n in names
                if n.startswith("xl/worksheets/") and n.lower().endswith(".xml")
            ]

            def _sheet_sort_key(member_path: str) -> tuple[int, str]:
                m = _SHEET_NUM_RE.search(member_path)
                return (int(m.group(1)) if m else 10**9, member_path)

            candidates.sort(key=_sheet_sort_key)
            for idx, member_path in enumerate(candidates, start=1):
                sheets.append((f"Sheet{idx}", member_path))

        return sheets, remaining

    @classmethod
    def _parse_xlsx(cls, data: bytes, stem: str) -> tuple[str, int, list[str]]:
        warnings: list[str] = []
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as exc:
            raise DocumentParseError(f"Invalid XLSX archive: {exc}") from exc

        with zf:
            names = cls._validate_zip_entry_count(zf, "XLSX")
            remaining = cls.MAX_ZIP_XML_BYTES

            shared_strings: list[str] = []
            if "xl/sharedStrings.xml" in names:
                ss_bytes = cls._read_zip_member_safe(
                    zf, "xl/sharedStrings.xml", max_bytes=remaining
                )
                remaining -= len(ss_bytes)
                ss_root = cls._parse_xml_bytes(ss_bytes, "xl/sharedStrings.xml")
                for el in ss_root:
                    if _local_name(el.tag) == "si":
                        shared_strings.append(_extract_spreadsheet_text(el))

            sheet_entries, remaining = cls._resolve_xlsx_sheets(zf, names, remaining)
            if not sheet_entries:
                raise DocumentParseError("Invalid XLSX archive: no worksheets found.")

            sheet_sections: list[str] = []
            cumulative_chars = len(stem) + 4
            for sheet_name, member_path in sheet_entries:
                sheet_bytes = cls._read_zip_member_safe(zf, member_path, max_bytes=remaining)
                remaining -= len(sheet_bytes)
                sheet_root = cls._parse_xml_bytes(sheet_bytes, member_path)

                sparse_rows: list[dict[int, str]] = []
                active_cols: set[int] = set()
                row_limit_hit = False

                for row_el in sheet_root.iter():
                    if _local_name(row_el.tag) != "row":
                        continue
                    if len(sparse_rows) >= cls.MAX_ROWS_PER_TABLE:
                        row_limit_hit = True
                        break
                    row_map: dict[int, str] = {}
                    next_col = 0
                    for cell_el in row_el:
                        if _local_name(cell_el.tag) != "c":
                            continue
                        ref = _get_attr(cell_el, "r")
                        parsed_col = cls._col_ref_to_index(ref)
                        col_idx = parsed_col if parsed_col is not None else next_col
                        if col_idx < 0 or col_idx >= cls.MAX_XLSX_COL_INDEX:
                            raise DocumentParseError(
                                f"Sheet '{sheet_name}' cell column index {col_idx} exceeds "
                                f"maximum allowed column index ({cls.MAX_XLSX_COL_INDEX})."
                            )
                        next_col = col_idx + 1

                        cell_type = (_get_attr(cell_el, "t") or "").strip()
                        val_text = ""

                        if cell_type == "inlineStr":
                            for sub in cell_el:
                                if _local_name(sub.tag) == "is":
                                    val_text = _extract_spreadsheet_text(sub)
                                    break
                        else:
                            raw_v: str | None = None
                            for sub in cell_el:
                                if _local_name(sub.tag) == "v" and sub.text is not None:
                                    raw_v = sub.text
                                    break
                            if raw_v is not None:
                                if cell_type == "s":
                                    try:
                                        s_idx = int(raw_v.strip())
                                        if s_idx < 0:
                                            raise IndexError("Negative shared string index")
                                        val_text = shared_strings[s_idx]
                                    except (ValueError, IndexError):
                                        warnings.append(
                                            f"Sheet '{sheet_name}' referenced missing shared string index '{raw_v}'."
                                        )
                                        val_text = raw_v
                                elif cell_type == "b":
                                    val_text = "TRUE" if raw_v.strip() == "1" else "FALSE"
                                else:
                                    val_text = raw_v

                        if val_text.strip():
                            cumulative_chars += len(val_text) + 3
                            if cumulative_chars > cls.MAX_OUTPUT_CHARS:
                                raise DocumentParseError(
                                    f"XLSX parsed output exceeded maximum allowed size "
                                    f"({cls.MAX_OUTPUT_CHARS} characters)."
                                )
                            row_map[col_idx] = val_text
                            active_cols.add(col_idx)

                    if row_map:
                        sparse_rows.append(row_map)

                if row_limit_hit:
                    warnings.append(
                        f"Sheet '{sheet_name}' truncated at {cls.MAX_ROWS_PER_TABLE} rows."
                    )

                if not sparse_rows or not active_cols:
                    warnings.append(f"Sheet '{sheet_name}' contained no extractable data.")
                    continue

                sorted_cols = sorted(active_cols)
                if len(sorted_cols) > cls.MAX_XLSX_ACTIVE_COLS:
                    warnings.append(
                        f"Sheet '{sheet_name}' truncated from {len(sorted_cols)} to "
                        f"{cls.MAX_XLSX_ACTIVE_COLS} active columns."
                    )
                    sorted_cols = sorted_cols[: cls.MAX_XLSX_ACTIVE_COLS]

                # Render ONLY active non-empty columns (never dense `range(min_col, max_col + 1)`)
                projected_rows = [
                    [row_map.get(c, "") for c in sorted_cols]
                    for row_map in sparse_rows
                ]
                table_md = cls._rows_to_markdown_table(projected_rows)
                if table_md:
                    section = f"## Sheet: {sheet_name}\n\n{table_md}"
                    if sum(len(s) for s in sheet_sections) + len(section) > cls.MAX_OUTPUT_CHARS:
                        raise DocumentParseError(
                            f"XLSX parsed output exceeded maximum allowed size "
                            f"({cls.MAX_OUTPUT_CHARS} characters)."
                        )
                    sheet_sections.append(section)

        if not sheet_sections:
            raise DocumentParseError("Document contains no extractable text.")

        markdown_content = f"# {stem}\n\n" + "\n\n".join(sheet_sections)
        return markdown_content, len(sheet_entries), warnings

    @classmethod
    def _parse_pdf(cls, data: bytes, stem: str) -> tuple[str, int, list[str]]:
        try:
            import pypdf  # type: ignore[import-not-found]
        except ImportError as exc:
            raise DocumentParseError(
                "PDF parsing requires optional dependency 'pypdf'. "
                "Install via `pip install pyharness[docs]` or convert to MD/DOCX/XLSX/CSV."
            ) from exc

        warnings: list[str] = []
        try:
            reader = pypdf.PdfReader(io.BytesIO(data))
        except Exception as exc:
            raise DocumentParseError(f"Invalid PDF document: {exc}") from exc

        page_sections: list[str] = []
        cumulative_chars = len(stem) + 4
        total_pages = len(reader.pages)
        for idx, page in enumerate(reader.pages, start=1):
            try:
                page_text = (page.extract_text() or "").strip()
            except Exception as exc:
                warnings.append(f"Failed to extract text from page {idx}: {exc}")
                continue
            if page_text:
                section = f"## Page {idx}\n\n{page_text}"
                cumulative_chars += len(section) + 2
                if cumulative_chars > cls.MAX_OUTPUT_CHARS:
                    raise DocumentParseError(
                        f"PDF parsed output exceeded maximum allowed size ({cls.MAX_OUTPUT_CHARS} characters)."
                    )
                page_sections.append(section)
            else:
                warnings.append(f"Page {idx} contained no extractable text.")

        if not page_sections:
            raise DocumentParseError("Document contains no extractable text.")

        markdown_content = f"# {stem}\n\n" + "\n\n".join(page_sections)
        return markdown_content, max(1, total_pages), warnings

    @classmethod
    def parse_bytes(cls, data: bytes, filename: str) -> ParsedDocument:
        """Parse uploaded document bytes into clean, structure-preserving Markdown."""
        if not data:
            raise DocumentParseError("Document content is empty.")
        if len(data) > cls.MAX_INPUT_BYTES:
            raise DocumentParseError(
                f"Document size ({len(data)} bytes) exceeds maximum allowed limit ({cls.MAX_INPUT_BYTES} bytes)."
            )

        path = Path(filename or "")
        ext = path.suffix.lower()
        if ext not in cls.SUPPORTED_EXTENSIONS:
            supported = ", ".join(sorted(cls.SUPPORTED_EXTENSIONS))
            raise DocumentParseError(
                f"Unsupported document extension '{ext or '(none)'}'. Supported: {supported}"
            )

        stem = path.stem or "Document"

        if ext in {".md", ".markdown"}:
            fmt = "markdown"
            md, count, warnings = cls._parse_markdown(data)
        elif ext in {".txt", ".log"}:
            fmt = "text"
            md, count, warnings = cls._parse_text(data, stem)
        elif ext == ".csv":
            fmt = "csv"
            md, count, warnings = cls._parse_csv(data, stem)
        elif ext == ".json":
            fmt = "json"
            md, count, warnings = cls._parse_json(data, stem)
        elif ext == ".docx":
            fmt = "docx"
            md, count, warnings = cls._parse_docx(data)
        elif ext == ".xlsx":
            fmt = "xlsx"
            md, count, warnings = cls._parse_xlsx(data, stem)
        elif ext == ".pdf":
            fmt = "pdf"
            md, count, warnings = cls._parse_pdf(data, stem)
        else:
            raise DocumentParseError(f"Unsupported document extension '{ext}'.")

        if not md.strip():
            raise DocumentParseError("Document contains no extractable text.")
        if len(md) > cls.MAX_OUTPUT_CHARS:
            raise DocumentParseError(
                f"Parsed document output ({len(md)} chars) exceeds maximum allowed limit ({cls.MAX_OUTPUT_CHARS} chars)."
            )

        return ParsedDocument(
            filename=path.name or filename,
            format=fmt,
            markdown_content=md,
            char_count=len(md),
            page_or_sheet_count=count,
            warnings=warnings,
        )

    @classmethod
    def parse_file(cls, path: str | Path) -> ParsedDocument:
        """Convenience wrapper to read a local file and parse it via `parse_bytes`."""
        file_path = Path(path)
        if not file_path.is_file():
            raise DocumentParseError(f"Document file not found: '{file_path}'.")
        size = file_path.stat().st_size
        if size > cls.MAX_INPUT_BYTES:
            raise DocumentParseError(
                f"Document file '{file_path.name}' ({size} bytes) exceeds maximum allowed limit ({cls.MAX_INPUT_BYTES} bytes)."
            )
        return cls.parse_bytes(file_path.read_bytes(), file_path.name)
