from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import re
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass
from typing import Any

import httpx

from pyharness.rag.chunker import ChildChunk, HierarchicalChunker, ParentChunk
from pyharness.rag.qdrant_store import BaseVectorStore
from pyharness.rag.query_rewriter import QueryRewriter
from pyharness.runtime.engine import ToolRegistry
from pyharness.runtime.schemas import Message, RiskLevel, ToolSpec
from pyharness.security.auth import current_principal


def tokenize_mixed(text: str) -> list[str]:
    """
    Zero-dependency bilingual (Chinese + English/Code) tokenizer:
    - Extracts lowercase alphanumeric/identifier tokens for English & technical codes (e.g. `sf6`, `bge-m3`, `inc-01`).
    - Extracts Chinese unigrams + bigrams so domain phrases (`断路器`, `温升异常`, `精排`) match accurately.
    """
    text_lower = text.lower()
    tokens: list[str] = []
    tokens.extend(re.findall(r"[a-z0-9][a-z0-9_\-\.]*[a-z0-9]|[a-z0-9]", text_lower))
    for span in re.findall(r"[\u4e00-\u9fff]+", text_lower):
        for ch in span:
            tokens.append(ch)
        for i in range(len(span) - 1):
            tokens.append(span[i : i + 2])
    return tokens


def _matches_filter(chunk: ChildChunk | None, metadata_filter: dict[str, Any] | None) -> bool:
    if not metadata_filter:
        return True
    if chunk is None:
        return False
    for k, v in metadata_filter.items():
        if k == "_acl_tenant":
            doc_tenant = chunk.metadata.get("tenant_id")
            is_public = chunk.metadata.get("visibility") == "public"
            if not is_public and doc_tenant != str(v):
                return False
            continue
        if k == "doc_id" and chunk.doc_id != v:
            return False
        if k == "source" and chunk.source != v:
            return False
        if k not in {"doc_id", "source"} and chunk.metadata.get(k) != str(v):
            return False
    return True


class BM25Index:
    """Standard Okapi BM25 sparse lexical retriever (k1=1.5, b=0.75) supporting idempotent updates."""

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._docs: dict[str, tuple[Counter[str], int]] = {}
        self._df: Counter[str] = Counter()
        self._avgdl: float = 0.0

    def _recompute_avgdl(self) -> None:
        if not self._docs:
            self._avgdl = 0.0
        else:
            self._avgdl = sum(dl for _, dl in self._docs.values()) / len(self._docs)

    def remove_documents(self, doc_ids: list[str]) -> None:
        removed = False
        for did in doc_ids:
            entry = self._docs.pop(did, None)
            if entry is not None:
                removed = True
                tf, _ = entry
                for term in tf:
                    self._df[term] -= 1
                    if self._df[term] <= 0:
                        del self._df[term]
        if removed:
            self._recompute_avgdl()

    def add_documents(self, items: list[tuple[str, str]]) -> None:
        if not items:
            return
        # Deduplicate batch by doc_id (keep last) so `_df` is never corrupted by duplicate entries
        deduped: dict[str, str] = {}
        for doc_id, text in items:
            deduped[doc_id] = text

        self.remove_documents([doc_id for doc_id in deduped if doc_id in self._docs])
        for doc_id, text in deduped.items():
            toks = tokenize_mixed(text)
            tf = Counter(toks)
            self._docs[doc_id] = (tf, len(toks))
            for term in tf:
                self._df[term] += 1
        self._recompute_avgdl()

    def search(
        self,
        query: str,
        top_k: int = 10,
        allowed_ids: set[str] | None = None,
    ) -> list[tuple[str, float]]:
        n_docs = len(self._docs)
        if n_docs == 0:
            return []
        q_tokens = tokenize_mixed(query)
        scores: list[tuple[str, float]] = []
        for doc_id, (tf_map, dl) in self._docs.items():
            if allowed_ids is not None and doc_id not in allowed_ids:
                continue
            score = 0.0
            for term in q_tokens:
                tf = tf_map.get(term, 0)
                if tf == 0:
                    continue
                df = self._df[term]
                idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / max(1e-6, self._avgdl)))
                score += idf * (tf * (self.k1 + 1.0)) / denom
            if score > 0:
                scores.append((doc_id, score))
        scores.sort(key=lambda x: -x[1])
        return scores[:top_k]


class BaseEmbedder(ABC):
    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    async def aclose(self) -> None:
        return None


class HashingSemanticEmbedder(BaseEmbedder):
    """
    Lightweight deterministic feature-hashing embedder (character 2/3-gram + token projection
    via cross-process stable BLAKE2b) for zero-dependency local/CI testing and persistent Qdrant
    restarts. Swap to `OpenAICompatibleEmbedder` (BGE-M3) in production.
    """

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dim
            toks = tokenize_mixed(text)
            clean = re.sub(r"\s+", "", text.lower())
            trigrams = [clean[i : i + 3] for i in range(max(0, len(clean) - 2))]
            for feat in toks + trigrams:
                h = int.from_bytes(
                    hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest(),
                    "little",
                )
                idx = h % self.dim
                sign = 1.0 if (h & 1) == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


class OpenAICompatibleEmbedder(BaseEmbedder):
    """Production embedder supporting BGE-M3 / vLLM / DashScope / OpenAI `/v1/embeddings`."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str = "BAAI/bge-m3",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(timeout=30.0)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        resp = await self._client.post(
            f"{self.base_url}/embeddings",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "input": texts},
        )
        resp.raise_for_status()
        data = resp.json()["data"]
        return [item["embedding"] for item in sorted(data, key=lambda x: x["index"])]

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


class DenseVectorIndex(BaseVectorStore):
    """In-memory cosine similarity vector store implementing `BaseVectorStore`."""

    def __init__(self, embedder: BaseEmbedder | None = None) -> None:
        self.embedder = embedder or HashingSemanticEmbedder()
        self._vectors: dict[str, list[float]] = {}
        self._chunks: dict[str, ChildChunk] = {}
        self._parents: dict[str, ParentChunk] = {}

    @property
    def store_name(self) -> str:
        return "memory"

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a)) or 1.0
        nb = math.sqrt(sum(y * y for y in b)) or 1.0
        return dot / (na * nb)

    async def add_documents(self, items: list[tuple[str, str]]) -> None:
        if not items:
            return
        vecs = await self.embedder.embed([txt for _, txt in items])
        for (doc_id, _), vec in zip(items, vecs):
            self._vectors[doc_id] = vec

    async def upsert_chunks(
        self,
        chunks: list[ChildChunk],
        parent_map: dict[str, ParentChunk],
    ) -> None:
        if not chunks:
            return
        vecs = await self.embedder.embed([c.content for c in chunks])
        for chunk, vec in zip(chunks, vecs):
            self._vectors[chunk.chunk_id] = vec
            self._chunks[chunk.chunk_id] = chunk
            if chunk.parent_id in parent_map:
                self._parents[chunk.parent_id] = parent_map[chunk.parent_id]

    async def delete_by_doc_id(self, doc_id: str) -> None:
        to_del = [cid for cid, c in self._chunks.items() if c.doc_id == doc_id]
        for cid in to_del:
            self._chunks.pop(cid, None)
            self._vectors.pop(cid, None)
        parent_del = [pid for pid, p in self._parents.items() if p.doc_id == doc_id]
        for pid in parent_del:
            self._parents.pop(pid, None)

    async def delete_chunk_ids(self, chunk_ids: list[str]) -> None:
        for cid in chunk_ids:
            self._chunks.pop(cid, None)
            self._vectors.pop(cid, None)

    async def search(
        self,
        query: str,
        top_k: int = 10,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[tuple[str, float]]:
        if not self._vectors:
            return []
        q_vec = (await self.embedder.embed([query]))[0]
        scored: list[tuple[str, float]] = []
        for cid, vec in self._vectors.items():
            if metadata_filter and not _matches_filter(self._chunks.get(cid), metadata_filter):
                continue
            scored.append((cid, self._cosine(q_vec, vec)))
        scored.sort(key=lambda x: -x[1])
        return scored[:top_k]

    async def load_persisted_chunks(self) -> tuple[dict[str, ParentChunk], dict[str, ChildChunk]]:
        return dict(self._parents), dict(self._chunks)

    async def aclose(self) -> None:
        await self.embedder.aclose()


class BaseReranker(ABC):
    @abstractmethod
    async def rerank(
        self, query: str, candidates: list[tuple[str, str]], top_k: int
    ) -> list[tuple[str, float]]:
        raise NotImplementedError

    async def aclose(self) -> None:
        return None


class LexicalSemanticReranker(BaseReranker):
    """Lightweight Cross-Encoder-style pair scorer for offline/CI execution."""

    async def rerank(
        self, query: str, candidates: list[tuple[str, str]], top_k: int
    ) -> list[tuple[str, float]]:
        q_toks = set(tokenize_mixed(query))
        q_bigrams = {t for t in q_toks if len(t) >= 2}
        scored: list[tuple[str, float]] = []
        for cid, text in candidates:
            c_toks = set(tokenize_mixed(text))
            overlap_all = len(q_toks & c_toks) / max(1, len(q_toks))
            overlap_bi = len(q_bigrams & c_toks) / max(1, len(q_bigrams)) if q_bigrams else overlap_all
            exact_bonus = 0.35 if query.lower().strip() in text.lower() else 0.0
            score = 0.45 * overlap_all + 0.55 * overlap_bi + exact_bonus
            scored.append((cid, round(score, 5)))
        scored.sort(key=lambda x: -x[1])
        return scored[:top_k]


class HTTPCrossEncoderReranker(BaseReranker):
    """Production Cross-Encoder Reranker client (compatible with BGE-Reranker / Jina / SiliconFlow)."""

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        model: str = "BAAI/bge-reranker-v2-m3",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.endpoint = endpoint
        self.api_key = api_key
        self.model = model
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(timeout=30.0)

    async def rerank(
        self, query: str, candidates: list[tuple[str, str]], top_k: int
    ) -> list[tuple[str, float]]:
        if not candidates:
            return []
        resp = await self._client.post(
            self.endpoint,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "query": query,
                "documents": [txt for _, txt in candidates],
                "top_n": top_k,
            },
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        out: list[tuple[str, float]] = []
        n_cands = len(candidates)
        for item in results:
            if not isinstance(item, dict):
                continue
            try:
                idx = int(item["index"])
                rel_score = float(item["relevance_score"])
            except (KeyError, TypeError, ValueError):
                continue
            if 0 <= idx < n_cands:
                out.append((candidates[idx][0], rel_score))
        out.sort(key=lambda x: -x[1])
        return out[:top_k]

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


def reciprocal_rank_fusion(
    ranked_lists: list[list[tuple[str, float]]],
    k: int = 60,
) -> list[tuple[str, float]]:
    """Scale-invariant Reciprocal Rank Fusion: RRF(d) = sum_i 1 / (k + rank_i(d))."""
    fused: dict[str, float] = {}
    for rlist in ranked_lists:
        for rank, (doc_id, _score) in enumerate(rlist, start=1):
            fused[doc_id] = fused.get(doc_id, 0.0) + 1.0 / (k + rank)
    out = list(fused.items())
    out.sort(key=lambda x: -x[1])
    return out


@dataclass
class RetrievalHit:
    citation_id: int
    chunk_id: str
    parent_id: str
    source: str
    section_path: str
    score: float
    child_snippet: str
    parent_context: str


class HybridRAGPipeline:
    """
    End-to-end Enterprise Hybrid RAG Pipeline:
    Ingest (Hierarchical Table-Aware Parent-Child) -> BM25 + VectorStore (Memory or Qdrant)
    -> RRF -> Cross-Encoder Rerank -> Strict Multi-Tenant Metadata/ACL Filter -> Parent Context & Citations.
    """

    def __init__(
        self,
        embedder: BaseEmbedder | None = None,
        reranker: BaseReranker | None = None,
        rewriter: QueryRewriter | None = None,
        chunker: HierarchicalChunker | None = None,
        vector_store: BaseVectorStore | None = None,
        *,
        strict_anonymous_acl: bool | None = None,
    ) -> None:
        self.chunker = chunker or HierarchicalChunker()
        self.rewriter = rewriter or QueryRewriter()
        self.bm25 = BM25Index()
        self.dense: BaseVectorStore = vector_store or DenseVectorIndex(embedder=embedder)
        self.reranker = reranker or LexicalSemanticReranker()
        self._parents: dict[str, ParentChunk] = {}
        self._children: dict[str, ChildChunk] = {}
        self._index_lock = asyncio.Lock()
        self._strict_anonymous_acl = strict_anonymous_acl

    async def restore_from_store(self) -> dict[str, int]:
        """Hydrate in-memory BM25 lexical index and Parent/Child maps from persistent VectorStore (e.g. Qdrant)."""
        async with self._index_lock:
            parents, children = await self.dense.load_persisted_chunks()
            self._parents.update(parents)
            self._children.update(children)
            if children:
                self.bm25.add_documents([(cid, c.content) for cid, c in children.items()])
            return {"parents_restored": len(parents), "children_restored": len(children)}

    async def ingest_markdown(
        self,
        text: str,
        source: str,
        doc_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        *,
        is_admin: bool = False,
    ) -> dict[str, int]:
        parents, children = self.chunker.chunk_document(text=text, source=source, doc_id=doc_id)
        if not children:
            return {"parents_indexed": 0, "children_indexed": 0}

        clean_meta: dict[str, str] = {}
        if metadata:
            for k, v in metadata.items():
                if v is not None:
                    clean_meta[str(k)] = str(v)

        actual_doc_id = children[0].doc_id
        principal = current_principal.get()
        effective_admin = is_admin or (principal is not None and principal.is_admin)

        async with self._index_lock:
            existing_chunks = [c for c in self._children.values() if c.doc_id == actual_doc_id]
            if existing_chunks and not effective_admin:
                existing_tenants = {
                    c.metadata.get("tenant_id")
                    for c in existing_chunks
                    if c.metadata.get("tenant_id") is not None
                }
                existing_public = any(
                    c.metadata.get("visibility") == "public" for c in existing_chunks
                )
                incoming_tenant = clean_meta.get("tenant_id")
                if existing_tenants and (
                    incoming_tenant is None or any(t != incoming_tenant for t in existing_tenants)
                ):
                    raise PermissionError(
                        f"Not authorized to overwrite document '{actual_doc_id}' owned by another tenant."
                    )
                if (
                    existing_public
                    and incoming_tenant is not None
                    and clean_meta.get("visibility") != "public"
                ):
                    raise PermissionError(
                        f"Not authorized to overwrite public document '{actual_doc_id}'."
                    )

            parent_batch: dict[str, ParentChunk] = {p.parent_id: p for p in parents}
            items: list[tuple[str, str]] = []
            for c in children:
                if clean_meta:
                    c.metadata.update(clean_meta)
                items.append((c.chunk_id, c.content))

            # Upsert new vectors FIRST so a transient embedding/store error never wipes prior state
            await self.dense.upsert_chunks(children, parent_batch)

            stale_cids = [c.chunk_id for c in existing_chunks]
            new_cids = {c.chunk_id for c in children}
            obsolete_cids = [cid for cid in stale_cids if cid not in new_cids]
            if obsolete_cids:
                await self.dense.delete_chunk_ids(obsolete_cids)

            if stale_cids:
                self.bm25.remove_documents(stale_cids)
            for cid in obsolete_cids:
                self._children.pop(cid, None)

            new_pids = set(parent_batch.keys())
            for pid in [
                pid
                for pid, p in self._parents.items()
                if p.doc_id == actual_doc_id and pid not in new_pids
            ]:
                self._parents.pop(pid, None)

            for pid, p in parent_batch.items():
                self._parents[pid] = p
            for c in children:
                self._children[c.chunk_id] = c

            self.bm25.add_documents(items)
            return {"parents_indexed": len(parents), "children_indexed": len(children)}

    def list_documents(
        self,
        *,
        tenant_id: str | None = None,
        is_admin: bool = False,
    ) -> list[dict[str, Any]]:
        """List indexed documents grouped by `doc_id` with optional tenant ACL filtering."""
        grouped: dict[str, list[ChildChunk]] = {}
        for chunk in self._children.values():
            grouped.setdefault(chunk.doc_id, []).append(chunk)

        docs: list[dict[str, Any]] = []
        for doc_id, chunks in grouped.items():
            first = chunks[0]
            meta = dict(first.metadata)
            doc_tenant = meta.get("tenant_id")
            visibility = meta.get("visibility", "private")

            if tenant_id is not None and not is_admin:
                if doc_tenant != tenant_id and visibility != "public":
                    continue

            parent_ids = {c.parent_id for c in chunks}
            docs.append(
                {
                    "doc_id": doc_id,
                    "source": first.source,
                    "tenant_id": doc_tenant,
                    "visibility": visibility,
                    "chunk_count": len(chunks),
                    "parent_count": len(parent_ids),
                    "preview": first.content[:240],
                    "metadata": meta,
                }
            )

        docs.sort(key=lambda d: (d["source"], d["doc_id"]))
        return docs

    async def delete_document(
        self,
        doc_id: str,
        *,
        tenant_id: str | None = None,
        is_admin: bool = False,
    ) -> bool:
        """Delete a document from BM25, Parent/Child maps, and the dense VectorStore with tenant ACL enforcement."""
        async with self._index_lock:
            matching = [c for c in self._children.values() if c.doc_id == doc_id]
            if not matching:
                return False

            if tenant_id is not None and not is_admin:
                doc_tenants = {c.metadata.get("tenant_id") for c in matching}
                visibilities = {c.metadata.get("visibility", "private") for c in matching}
                if "public" in visibilities or any(t != tenant_id for t in doc_tenants):
                    raise PermissionError(f"Not authorized to delete document '{doc_id}'.")

            cids = [c.chunk_id for c in matching]
            self.bm25.remove_documents(cids)
            for cid in cids:
                self._children.pop(cid, None)

            parent_ids = {c.parent_id for c in matching}
            for pid in parent_ids:
                self._parents.pop(pid, None)
            for pid in [pid for pid, p in self._parents.items() if p.doc_id == doc_id]:
                self._parents.pop(pid, None)

            await self.dense.delete_by_doc_id(doc_id)
            return True

    async def search(
        self,
        query: str,
        top_k: int = 3,
        mode: str = "hybrid_rerank",  # "dense" | "bm25" | "hybrid" | "hybrid_rerank"
        recent_history: list[Message] | None = None,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[RetrievalHit]:
        rq = await self.rewriter.rewrite(query, recent_history=recent_history)
        recall_k = max(top_k * 4, 12)

        local_children = dict(self._children)
        local_parents = dict(self._parents)

        allowed_ids: set[str] | None = None
        if metadata_filter:
            allowed_ids = {
                cid for cid, c in local_children.items() if _matches_filter(c, metadata_filter)
            }

        remote_children: dict[str, ChildChunk] = {}
        remote_parents: dict[str, ParentChunk] = {}

        ranked_lists: list[list[tuple[str, float]]] = []
        for sq in rq.sub_queries:
            if mode in ("bm25", "hybrid", "hybrid_rerank"):
                ranked_lists.append(self.bm25.search(sq, top_k=recall_k, allowed_ids=allowed_ids))
            if mode in ("dense", "hybrid", "hybrid_rerank"):
                payload_hits = await self.dense.search_with_payloads(
                    sq, top_k=recall_k, metadata_filter=metadata_filter
                )
                dense_rank: list[tuple[str, float]] = []
                for cid, score, r_child, r_parent in payload_hits:
                    if r_child is not None:
                        if metadata_filter and not _matches_filter(r_child, metadata_filter):
                            continue
                        if cid not in local_children:
                            remote_children[cid] = r_child
                        if r_parent is not None and r_parent.parent_id not in local_parents:
                            remote_parents[r_parent.parent_id] = r_parent
                    dense_rank.append((cid, score))
                ranked_lists.append(dense_rank)

        if len(ranked_lists) == 1:
            merged = ranked_lists[0]
        else:
            merged = reciprocal_rank_fusion(ranked_lists, k=60)

        def _get_child(cid: str) -> ChildChunk | None:
            return local_children.get(cid) or remote_children.get(cid)

        if mode == "hybrid_rerank" and merged:
            cand_pairs: list[tuple[str, str]] = []
            for cid, _ in merged[:recall_k]:
                ch = _get_child(cid)
                if ch is not None:
                    cand_pairs.append((cid, ch.content))
            final_ranked = await self.reranker.rerank(rq.rewritten, cand_pairs, top_k=top_k)
        else:
            final_ranked = [(cid, sc) for cid, sc in merged if _get_child(cid) is not None][:top_k]

        hits: list[RetrievalHit] = []
        for idx, (cid, score) in enumerate(final_ranked, start=1):
            child = _get_child(cid)
            if child is None:
                continue
            parent = local_parents.get(child.parent_id) or remote_parents.get(child.parent_id)
            parent_text = parent.content if parent is not None else child.content
            hits.append(
                RetrievalHit(
                    citation_id=idx,
                    chunk_id=cid,
                    parent_id=child.parent_id,
                    source=child.source,
                    section_path=child.section_path,
                    score=round(score, 5),
                    child_snippet=child.content,
                    parent_context=parent_text,
                )
            )
        return hits

    def _requires_public_only_when_anonymous(self) -> bool:
        if self._strict_anonymous_acl is not None:
            return self._strict_anonymous_acl
        if os.getenv("HARNESS_AUTH_MODE", "").strip().lower() == "enforce":
            return True
        if self.dense.store_name != "memory":
            return True
        return any(
            "tenant_id" in c.metadata or "visibility" in c.metadata
            for c in self._children.values()
        )

    async def search_as_tool(self, query: str, top_k: int = 3) -> str:
        clamped_top_k = max(1, min(int(top_k), 20))
        principal = current_principal.get()
        acl_filter: dict[str, Any] | None = None
        if principal is None:
            if self._requires_public_only_when_anonymous():
                acl_filter = {"visibility": "public"}
        elif not principal.is_admin:
            acl_filter = {"_acl_tenant": principal.tenant_id}

        hits = await self.search(
            query=query,
            top_k=clamped_top_k,
            mode="hybrid_rerank",
            metadata_filter=acl_filter,
        )
        payload = [
            {
                "citation": f"[{h.citation_id}]",
                "source": h.source,
                "section": h.section_path,
                "score": h.score,
                "content": h.parent_context,
            }
            for h in hits
        ]
        return json.dumps(payload, ensure_ascii=False)

    async def aclose(self) -> None:
        await self.dense.aclose()
        reranker_aclose = getattr(self.reranker, "aclose", None)
        if callable(reranker_aclose):
            await reranker_aclose()

    def register_tools(self, registry: ToolRegistry) -> None:
        registry.register(
            ToolSpec(
                name="rag_search",
                description="企业多源知识库混合检索工具（BM25 + 稠密向量 RRF 融合 + Cross-Encoder 精排，返回带 [1][2] 编号的父块上下文证据）",
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "需要检索的业务问题或技术术语"},
                        "top_k": {"type": "integer", "description": "返回前 K 条最权威证据，默认 3"},
                    },
                    "required": ["query"],
                },
                risk_level=RiskLevel.LOW,
            ),
            self.search_as_tool,
        )
