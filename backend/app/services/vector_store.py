"""Vector database (ChromaDB) for RAG over candidate profiles.

Embeddings are computed here (not inside Chroma) so we control the backend:
  minilm - all-MiniLM-L6-v2 via ONNX (downloaded once, ~80 MB, runs on CPU, free)
  hash   - dependency-free hashing embedder (lexical) used as an automatic fallback
Collections are namespaced per backend so vectors from different models never mix.
"""
import asyncio
import hashlib
import logging
import math
import re
import threading
from typing import Optional

import numpy as np

from ..config import get_settings

log = logging.getLogger("hirewise.vector")

STOP = set("a an the and or of to in for with on at by from is are was were be as that this it its we you i our your their".split())
DIM = 384


def _hash_embed(texts: list[str]) -> list[list[float]]:
    out = []
    for t in texts:
        toks = [w for w in re.findall(r"[a-z0-9+#.]+", t.lower()) if w not in STOP and len(w) > 1]
        grams = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]
        v = np.zeros(DIM, dtype=np.float32)
        counts: dict[str, int] = {}
        for g in grams:
            counts[g] = counts.get(g, 0) + 1
        for g, c in counts.items():
            h = int.from_bytes(hashlib.md5(g.encode()).digest()[:8], "little")
            v[h % DIM] += (1 + math.log(c)) * (1 if (h >> 40) & 1 else -1)
        n = np.linalg.norm(v)
        out.append((v / n if n else v).tolist())
    return out


class VectorStore:
    def __init__(self):
        self._client = None
        self._col = None
        self.backend: Optional[str] = None
        self._embed_fn = None
        self._tlock = threading.RLock()

    # similarity -> 0..1 calibration (relevant matches sit in different ranges per backend)
    @property
    def calibration(self) -> tuple[float, float]:
        return (0.15, 0.62) if self.backend == "minilm" else (0.04, 0.38)

    def _init_sync(self):
        with self._tlock:
            self._init_locked()

    def _init_locked(self):
        if self._col is not None:
            return
        import chromadb

        s = get_settings()
        pref = s.embedding_backend.lower()
        if pref in ("auto", "minilm"):
            try:
                from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

                fn = ONNXMiniLM_L6_V2()
                fn(["warm up"])
                self._embed_fn, self.backend = (lambda texts: [list(map(float, e)) for e in fn(texts)]), "minilm"
            except Exception as e:  # noqa: BLE001
                if pref == "minilm":
                    raise
                log.warning("MiniLM embeddings unavailable (%s) - using hash embedder", str(e)[:120])
        if self._embed_fn is None:
            self._embed_fn, self.backend = _hash_embed, "hash"
        self._client = chromadb.PersistentClient(path=s.chroma_dir)
        self._col = self._client.get_or_create_collection(
            f"candidate_chunks_{self.backend}", metadata={"hnsw:space": "cosine"})
        log.info("Vector store ready (backend=%s, chunks=%d)", self.backend, self._col.count())

    # ------------------------------------------------------------------ sync ops
    def _add(self, candidate_id: str, chunks: list[dict], meta: dict):
        self._init_sync()
        with self._tlock:
            self._add_locked(candidate_id, chunks, meta)

    def _add_locked(self, candidate_id: str, chunks: list[dict], meta: dict):
        self._col.delete(where={"candidate_id": candidate_id})
        if not chunks:
            return
        texts = [c["text"] for c in chunks]
        self._col.add(
            ids=[f"{candidate_id}:{i}" for i in range(len(chunks))],
            documents=texts,
            embeddings=self._embed_fn(texts),
            metadatas=[{"candidate_id": candidate_id, "section": c["section"], **meta} for c in chunks],
        )

    def _delete(self, candidate_id: str):
        self._init_sync()
        with self._tlock:
            self._col.delete(where={"candidate_id": candidate_id})

    def _query(self, text: str, n: int, candidate_ids: Optional[list[str]], sections: Optional[list[str]]):
        self._init_sync()
        if self._col.count() == 0:
            return []
        where = None
        conds = []
        if candidate_ids is not None:
            conds.append({"candidate_id": {"$in": candidate_ids}})
        if sections:
            conds.append({"section": {"$in": sections}})
        if len(conds) == 1:
            where = conds[0]
        elif conds:
            where = {"$and": conds}
        res = self._col.query(query_embeddings=self._embed_fn([text]), n_results=min(n, self._col.count()), where=where)
        hits = []
        for doc, md, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
            hits.append({"candidate_id": md["candidate_id"], "section": md["section"], "text": doc,
                         "similarity": round(1 - float(dist), 4)})
        return hits

    def _count(self) -> int:
        self._init_sync()
        return self._col.count()

    # ------------------------------------------------------------------ async API
    async def add_candidate(self, candidate_id: str, chunks: list[dict], meta: Optional[dict] = None):
        await asyncio.to_thread(self._add, candidate_id, chunks, meta or {})

    async def delete_candidate(self, candidate_id: str):
        await asyncio.to_thread(self._delete, candidate_id)

    async def query(self, text: str, n: int = 5, candidate_ids: Optional[list[str]] = None,
                    sections: Optional[list[str]] = None) -> list[dict]:
        if candidate_ids is not None and not candidate_ids:
            return []
        return await asyncio.to_thread(self._query, text, n, candidate_ids, sections)

    async def count(self) -> int:
        return await asyncio.to_thread(self._count)

    async def info(self) -> dict:
        n = await self.count()
        return {"backend": self.backend, "chunks": n, "engine": "chromadb"}

    def normalise(self, sim: float) -> float:
        lo, hi = self.calibration
        return max(0.0, min(1.0, (sim - lo) / (hi - lo)))


vector_store = VectorStore()
