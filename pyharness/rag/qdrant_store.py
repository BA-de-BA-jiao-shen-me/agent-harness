from __future__ import annotations

import logging
import urllib.parse
import uuid
from abc import ABC, abstractmethod
from typing import Any

import httpx

from pyharness.rag.chunker import ChildChunk, ParentChunk

logger = logging.getLogger(__name__)

_PAYLOAD_KEYWORD_INDEX_FIELDS: tuple[str, ...] = (
    "doc_id",
    "metadata.tenant_id",
    "metadata.visibility",
)


class BaseVectorStore(ABC):
    """Pluggable Dense Vector Store Seam (`DenseVectorIndex` | `QdrantVectorStore`)."""

    @property
    @abstractmethod
    def store_name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    async def upsert_chunks(
        self,
        chunks: list[ChildChunk],
        parent_map: dict[str, ParentChunk],
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def delete_by_doc_id(self, doc_id: str) -> None:
        raise NotImplementedError

    async def delete_chunk_ids(self, chunk_ids: list[str]) -> None:
        """Optionally delete specific obsolete chunk IDs (used for zero-downtime re-ingestion)."""
        return None

    @abstractmethod
    async def search(
        self,
        query: str,
        top_k: int = 10,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[tuple[str, float]]:
        raise NotImplementedError

    async def search_with_payloads(
        self,
        query: str,
        top_k: int = 10,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[tuple[str, float, ChildChunk | None, ParentChunk | None]]:
        """
        Search and optionally return hydrated `(chunk_id, score, ChildChunk, ParentChunk)` tuples
        so cross-Pod queries can serve hits even when a Pod's local memory cache lacks `chunk_id`.
        """
        raw_hits = await self.search(query=query, top_k=top_k, metadata_filter=metadata_filter)
        return [(cid, score, None, None) for cid, score in raw_hits]

    @abstractmethod
    async def load_persisted_chunks(self) -> tuple[dict[str, ParentChunk], dict[str, ChildChunk]]:
        raise NotImplementedError

    async def aclose(self) -> None:
        return None


class QdrantVectorStore(BaseVectorStore):
    """
    Production Persistent Vector Store backed by Qdrant v1 REST API (`http://qdrant:6333`).

    Highlights:
    - URL-encoded collection paths and cached `_collection_ready` state.
    - Deterministic UUIDv5 point IDs (`chunk_id` -> UUID) for 100% idempotent batched re-ingestion.
    - Handles HTTP 409 idempotently on concurrent collection creation and creates payload keyword
      indexes for `doc_id`, `metadata.tenant_id`, and `metadata.visibility`.
    - Persists both dense vectors and Parent/Child chunk payloads for cross-Pod retrieval & restart recovery.
    - Supports enterprise metadata/ACL filtering (`filter.must`) at search time.
    """

    def __init__(
        self,
        embedder: Any,
        url: str = "http://localhost:6333",
        collection_name: str = "pyharness_chunks",
        api_key: str | None = None,
        http_client: httpx.AsyncClient | None = None,
        *,
        batch_size: int = 64,
    ) -> None:
        self.embedder = embedder
        self.url = url.rstrip("/")
        self.collection_name = collection_name
        self._encoded_collection = urllib.parse.quote(collection_name, safe="")
        self.batch_size = max(1, int(batch_size))
        self._headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key:
            self._headers["api-key"] = api_key
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(timeout=30.0)
        self._collection_ready = False

    @property
    def store_name(self) -> str:
        return "qdrant"

    @property
    def _collection_url(self) -> str:
        return f"{self.url}/collections/{self._encoded_collection}"

    @staticmethod
    def point_id_for_chunk(chunk_id: str) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"pyharness-chunk:{chunk_id}"))

    async def _create_payload_indexes(self) -> None:
        for field_name in _PAYLOAD_KEYWORD_INDEX_FIELDS:
            try:
                resp = await self._client.put(
                    f"{self._collection_url}/index",
                    params={"wait": "true"},
                    headers=self._headers,
                    json={"field_name": field_name, "field_schema": "keyword"},
                )
                if resp.status_code not in (200, 201, 202, 404, 409):
                    logger.warning(
                        "Qdrant payload index creation for '%s' returned HTTP %s.",
                        field_name,
                        resp.status_code,
                    )
            except Exception as exc:
                logger.warning(
                    "Qdrant payload index creation skipped for '%s': %s", field_name, exc
                )

    async def _check_collection_exists(self) -> bool:
        if self._collection_ready:
            return True
        resp = await self._client.get(self._collection_url, headers=self._headers)
        if resp.status_code == 200:
            self._collection_ready = True
            return True
        if resp.status_code == 404:
            return False
        resp.raise_for_status()
        return False

    async def _ensure_collection(self, vector_dim: int | None = None) -> bool:
        if self._collection_ready:
            return True
        resp = await self._client.get(self._collection_url, headers=self._headers)
        if resp.status_code == 200:
            self._collection_ready = True
            return True
        if resp.status_code != 404:
            resp.raise_for_status()
        if vector_dim is None:
            sample = await self.embedder.embed(["dimension_probe"])
            vector_dim = len(sample[0])
        create_resp = await self._client.put(
            self._collection_url,
            headers=self._headers,
            json={"vectors": {"size": vector_dim, "distance": "Cosine"}},
        )
        if create_resp.status_code != 409:
            create_resp.raise_for_status()
        await self._create_payload_indexes()
        self._collection_ready = True
        return True

    async def delete_by_doc_id(self, doc_id: str) -> None:
        if not await self._check_collection_exists():
            return
        del_resp = await self._client.post(
            f"{self._collection_url}/points/delete",
            params={"wait": "true"},
            headers=self._headers,
            json={"filter": {"must": [{"key": "doc_id", "match": {"value": doc_id}}]}},
        )
        if del_resp.status_code == 404:
            self._collection_ready = False
            return
        del_resp.raise_for_status()

    async def delete_chunk_ids(self, chunk_ids: list[str]) -> None:
        if not chunk_ids:
            return
        if not await self._check_collection_exists():
            return
        for start in range(0, len(chunk_ids), self.batch_size):
            batch = chunk_ids[start : start + self.batch_size]
            point_ids = [self.point_id_for_chunk(cid) for cid in batch]
            del_resp = await self._client.post(
                f"{self._collection_url}/points/delete",
                params={"wait": "true"},
                headers=self._headers,
                json={"points": point_ids},
            )
            if del_resp.status_code == 404:
                self._collection_ready = False
                return
            del_resp.raise_for_status()

    async def upsert_chunks(
        self,
        chunks: list[ChildChunk],
        parent_map: dict[str, ParentChunk],
        *,
        batch_size: int | None = None,
    ) -> None:
        if not chunks:
            return
        eff_batch = max(1, int(batch_size if batch_size is not None else self.batch_size))
        for start in range(0, len(chunks), eff_batch):
            batch_chunks = chunks[start : start + eff_batch]
            vectors = await self.embedder.embed([c.content for c in batch_chunks])
            if not vectors:
                continue
            await self._ensure_collection(vector_dim=len(vectors[0]))

            points = []
            for chunk, vec in zip(batch_chunks, vectors):
                parent = parent_map.get(chunk.parent_id)
                points.append(
                    {
                        "id": self.point_id_for_chunk(chunk.chunk_id),
                        "vector": vec,
                        "payload": {
                            "chunk_id": chunk.chunk_id,
                            "parent_id": chunk.parent_id,
                            "doc_id": chunk.doc_id,
                            "source": chunk.source,
                            "section_path": chunk.section_path,
                            "content": chunk.content,
                            "is_table": chunk.is_table,
                            "metadata": chunk.metadata,
                            "parent_context": parent.content if parent else chunk.content,
                        },
                    }
                )

            up_resp = await self._client.put(
                f"{self._collection_url}/points",
                params={"wait": "true"},
                headers=self._headers,
                json={"points": points},
            )
            up_resp.raise_for_status()

    @staticmethod
    def _chunk_from_payload(pl: dict[str, Any]) -> tuple[ChildChunk | None, ParentChunk | None]:
        cid = pl.get("chunk_id")
        pid = pl.get("parent_id")
        if not cid or not pid:
            return None, None
        raw_meta = pl.get("metadata") or {}
        clean_meta = {str(k): str(v) for k, v in raw_meta.items() if v is not None}
        child = ChildChunk(
            chunk_id=str(cid),
            parent_id=str(pid),
            doc_id=str(pl.get("doc_id", "")),
            source=str(pl.get("source", "")),
            section_path=str(pl.get("section_path", "")),
            content=str(pl.get("content", "")),
            is_table=bool(pl.get("is_table", False)),
            metadata=clean_meta,
        )
        parent = ParentChunk(
            parent_id=str(pid),
            doc_id=str(pl.get("doc_id", "")),
            source=str(pl.get("source", "")),
            section_path=str(pl.get("section_path", "")),
            content=str(pl.get("parent_context", pl.get("content", ""))),
        )
        return child, parent

    async def search_with_payloads(
        self,
        query: str,
        top_k: int = 10,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[tuple[str, float, ChildChunk | None, ParentChunk | None]]:
        if not await self._check_collection_exists():
            return []

        q_vec = (await self.embedder.embed([query]))[0]
        body: dict[str, Any] = {
            "vector": q_vec,
            "limit": top_k,
            "with_payload": True,
        }
        if metadata_filter:
            must_clauses: list[dict[str, Any]] = []
            for k, v in metadata_filter.items():
                if k == "_acl_tenant":
                    must_clauses.append(
                        {
                            "should": [
                                {"key": "metadata.tenant_id", "match": {"value": v}},
                                {"key": "metadata.visibility", "match": {"value": "public"}},
                            ]
                        }
                    )
                    continue
                key_path = k if k in {"doc_id", "source"} else f"metadata.{k}"
                must_clauses.append({"key": key_path, "match": {"value": v}})
            body["filter"] = {"must": must_clauses}

        resp = await self._client.post(
            f"{self._collection_url}/points/search",
            headers=self._headers,
            json=body,
        )
        if resp.status_code == 404:
            self._collection_ready = False
            return []
        resp.raise_for_status()
        results = resp.json().get("result", [])
        hits: list[tuple[str, float, ChildChunk | None, ParentChunk | None]] = []
        for item in results:
            pl = item.get("payload")
            if not isinstance(pl, dict) or "chunk_id" not in pl:
                continue
            cid = str(pl["chunk_id"])
            score = float(item["score"])
            child, parent = self._chunk_from_payload(pl)
            hits.append((cid, score, child, parent))
        return hits

    async def search(
        self,
        query: str,
        top_k: int = 10,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[tuple[str, float]]:
        hits = await self.search_with_payloads(
            query=query, top_k=top_k, metadata_filter=metadata_filter
        )
        return [(cid, score) for cid, score, _, _ in hits]

    async def load_persisted_chunks(self) -> tuple[dict[str, ParentChunk], dict[str, ChildChunk]]:
        if not await self._check_collection_exists():
            return {}, {}

        parents: dict[str, ParentChunk] = {}
        children: dict[str, ChildChunk] = {}
        next_offset: Any = None

        while True:
            req_body: dict[str, Any] = {
                "limit": 256,
                "with_payload": True,
                "with_vector": False,
            }
            if next_offset is not None:
                req_body["offset"] = next_offset
            resp = await self._client.post(
                f"{self._collection_url}/points/scroll",
                headers=self._headers,
                json=req_body,
            )
            if resp.status_code == 404:
                self._collection_ready = False
                return {}, {}
            resp.raise_for_status()
            res_obj = resp.json().get("result", {})
            points = res_obj.get("points", [])
            for pt in points:
                pl = pt.get("payload") or {}
                child, parent = self._chunk_from_payload(pl)
                if child is None or parent is None:
                    continue
                children[child.chunk_id] = child
                if parent.parent_id not in parents:
                    parents[parent.parent_id] = parent
            next_offset = res_obj.get("next_page_offset")
            if next_offset is None or not points:
                break

        return parents, children

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
        embedder_aclose = getattr(self.embedder, "aclose", None)
        if callable(embedder_aclose):
            await embedder_aclose()
