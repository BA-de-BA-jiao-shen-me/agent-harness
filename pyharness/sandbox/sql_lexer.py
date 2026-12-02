from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SQLAnalysis:
    """Result of a single-pass dialect-aware SQL lexical scan."""

    statement_count: int
    first_keyword: str
    keywords: frozenset[str]
    has_where_clause: bool
    stripped_sql: str


def _is_ident_start(ch: str) -> bool:
    return ch == "_" or ch.isalpha()


def _is_ident_part(ch: str) -> bool:
    return ch == "_" or ch.isalnum()


def _match_dollar_tag(sql: str, pos: int) -> str | None:
    """
    Match a PostgreSQL dollar-quote delimiter (`$$` or `$tag$`) starting at `pos`.
    Positional parameters like `$1` do not match because a tag cannot start with a digit.
    """
    n = len(sql)
    if pos >= n or sql[pos] != "$":
        return None
    j = pos + 1
    if j < n and sql[j] == "$":
        return "$$"
    if j < n and _is_ident_start(sql[j]):
        j += 1
        while j < n and _is_ident_part(sql[j]):
            j += 1
        if j < n and sql[j] == "$":
            return sql[pos : j + 1]
    return None


def _scan_sql(sql: str, *, preserve_literals: bool = False) -> SQLAnalysis:
    if not isinstance(sql, str):
        raise TypeError("SQL input must be a string.")

    n = len(sql)
    i = 0
    out: list[str] = []
    keywords: set[str] = set()
    first_keyword = ""
    statement_count = 0
    current_stmt_has_token = False
    in_exec_comment = 0

    while i < n:
        ch = sql[i]

        # 1. Close an active MySQL/MariaDB executable comment `/*!50000 ... */`
        if in_exec_comment > 0 and ch == "*" and i + 1 < n and sql[i + 1] == "/":
            in_exec_comment -= 1
            out.append(" ")
            i += 2
            continue

        # 2. Single-line `--` comment
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            i += 2
            while i < n and sql[i] not in ("\n", "\r"):
                i += 1
            out.append(" ")
            continue

        # 3. MySQL single-line `#` comment
        if ch == "#":
            i += 1
            while i < n and sql[i] not in ("\n", "\r"):
                i += 1
            out.append(" ")
            continue

        # 4. Block comment `/* ... */` or MySQL/MariaDB executable comment `/*!50000 ... */`
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            # Check MySQL `/*!...*/` or MariaDB `/*M!...*/` executable comment
            if i + 2 < n and sql[i + 2] == "!":
                i += 3
                while i < n and sql[i].isdigit():
                    i += 1
                in_exec_comment += 1
                out.append(" ")
                continue
            if i + 3 < n and sql[i + 2] in ("M", "m") and sql[i + 3] == "!":
                i += 4
                while i < n and sql[i].isdigit():
                    i += 1
                in_exec_comment += 1
                out.append(" ")
                continue

            # Standard block comment: discard up to closing `*/` (or EOF if unclosed)
            i += 2
            while i < n:
                if sql[i] == "*" and i + 1 < n and sql[i + 1] == "/":
                    i += 2
                    break
                i += 1
            out.append(" ")
            continue

        # 5. Single-quoted string literal `'...'` (supports `''` and `\'` / `\\`)
        if ch == "'":
            start = i
            i += 1
            while i < n:
                c = sql[i]
                if c == "\\" and i + 1 < n:
                    i += 2
                    continue
                if c == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            current_stmt_has_token = True
            out.append(sql[start:i] if preserve_literals else "''")
            continue

        # 6. Double-quoted identifier / string `"..."` (supports `""`)
        if ch == '"':
            start = i
            i += 1
            while i < n:
                if sql[i] == '"':
                    if i + 1 < n and sql[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            current_stmt_has_token = True
            out.append(sql[start:i] if preserve_literals else '""')
            continue

        # 7. Backtick-quoted MySQL identifier `` `...` `` (supports `` `` ``)
        if ch == "`":
            start = i
            i += 1
            while i < n:
                if sql[i] == "`":
                    if i + 1 < n and sql[i + 1] == "`":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            current_stmt_has_token = True
            out.append(sql[start:i] if preserve_literals else "``")
            continue

        # 8. PostgreSQL dollar-quoted string `$$...$$` or `$tag$...$tag$`
        if ch == "$":
            tag = _match_dollar_tag(sql, i)
            if tag is not None:
                start = i
                tag_len = len(tag)
                end_pos = sql.find(tag, i + tag_len)
                if end_pos == -1:
                    i = n
                else:
                    i = end_pos + tag_len
                current_stmt_has_token = True
                out.append(sql[start:i] if preserve_literals else "''")
                continue

        # 9. Statement delimiter `;` outside strings and comments
        if ch == ";":
            if current_stmt_has_token:
                statement_count += 1
                current_stmt_has_token = False
            out.append(";")
            i += 1
            continue

        # 10. Whitespace
        if ch.isspace():
            out.append(ch)
            i += 1
            continue

        # 11. Unquoted identifier / SQL keyword
        if _is_ident_start(ch):
            start = i
            i += 1
            while i < n and _is_ident_part(sql[i]):
                i += 1
            word = sql[start:i]
            upper_word = word.upper()
            keywords.add(upper_word)
            if not first_keyword:
                first_keyword = upper_word
            current_stmt_has_token = True
            out.append(word)
            continue

        # 12. Numbers, operators, punctuation
        current_stmt_has_token = True
        out.append(ch)
        i += 1

    if current_stmt_has_token:
        statement_count += 1

    frozen_keywords = frozenset(keywords)
    return SQLAnalysis(
        statement_count=statement_count,
        first_keyword=first_keyword,
        keywords=frozen_keywords,
        has_where_clause="WHERE" in frozen_keywords,
        stripped_sql="".join(out),
    )


def strip_comments_and_literals(sql: str, *, preserve_literals: bool = False) -> str:
    """
    Strip SQL comments (`--`, `#`, `/* ... */`), unwrap MySQL executable comments
    (`/*!50000 ... */`), and optionally replace string literals with `''`.
    """
    return _scan_sql(sql, preserve_literals=preserve_literals).stripped_sql


def analyze_sql(sql: str) -> SQLAnalysis:
    """Analyze SQL in a single dialect-aware lexical pass with zero external dependencies."""
    return _scan_sql(sql, preserve_literals=False)


__all__ = [
    "SQLAnalysis",
    "analyze_sql",
    "strip_comments_and_literals",
]
