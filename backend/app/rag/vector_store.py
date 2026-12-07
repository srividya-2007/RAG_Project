from __future__ import annotations

import logging
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional

import chromadb

from app.core.config import get_settings

logger = logging.getLogger(__name__)

COLLECTION_NAME = "researchiq_documents"


class ChromaVectorStore:
    """ChromaDB vector storage wrapper supporting embedded persistent mode and HTTP client mode."""

    def __init__(self) -> None:
        self._client = None
        self._collection = None
        self._lock = Lock()
        self._mode = "uninitialized"

    def _ensure_collection(self):
        if self._collection is not None:
            return self._collection
        with self._lock:
            if self._collection is not None:
                return self._collection
            settings = get_settings()
            if settings.chroma_host.strip():
                self._client = chromadb.HttpClient(
                    host=settings.chroma_host.strip(),
                    port=settings.chroma_port,
                )
                self._mode = "http"
            else:
                persist_path = Path(settings.chroma_persist_dir)
                persist_path.mkdir(parents=True, exist_ok=True)
                self._client = chromadb.PersistentClient(path=str(persist_path))
                self._mode = "persistent"

            self._collection = self._client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
            return self._collection

    def upsert_chunks(
        self,
        *,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict[str, Any]],
    ) -> None:
        if not ids:
            return
        col = self._ensure_collection()
        col.upsert(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)

    def delete_document_chunks(self, document_id: str) -> None:
        col = self._ensure_collection()
        try:
            col.delete(where={"document_id": document_id})
        except Exception as exc:
            logger.warning("Chroma delete for document %s encountered: %s", document_id, exc)

    def query(
        self,
        *,
        query_embedding: List[float],
        organization_id: str,
        n_results: int = 12,
        document_ids: Optional[List[str]] = None,
        file_type: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        col = self._ensure_collection()
        clauses: List[dict[str, Any]] = [{"organization_id": organization_id}]
        if document_ids:
            clauses.append({"document_id": {"$in": document_ids}})
        if file_type:
            clauses.append({"file_type": file_type.lower()})

        where_filter: dict[str, Any] = clauses[0] if len(clauses) == 1 else {"$and": clauses}
        total_count = col.count()
        if total_count == 0:
            return []

        res = col.query(
            query_embeddings=[query_embedding],
            n_results=min(n_results, total_count),
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )
        ids_list = res.get("ids", [[]])[0]
        docs_list = res.get("documents", [[]])[0]
        metas_list = res.get("metadatas", [[]])[0]
        dists_list = res.get("distances", [[]])[0]

        hits: list[dict[str, Any]] = []
        for chroma_id, doc_txt, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
            # Cosine distance -> similarity in [0, 1]
            similarity = max(0.0, min(1.0, 1.0 - float(dist)))
            hits.append(
                {
                    "chroma_id": chroma_id,
                    "text": doc_txt,
                    "metadata": meta or {},
                    "vector_score": round(similarity, 4),
                }
            )
        return hits

    def stats(self) -> dict[str, Any]:
        try:
            col = self._ensure_collection()
            return {
                "status": "healthy",
                "mode": self._mode,
                "collection": COLLECTION_NAME,
                "total_vectors": col.count(),
            }
        except Exception as exc:
            return {"status": "unhealthy", "mode": self._mode, "error": str(exc)}


vector_store = ChromaVectorStore()
