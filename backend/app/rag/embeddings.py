from __future__ import annotations

import hashlib
import logging
import math
import os
from threading import Lock
from typing import List

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """
    Sentence-Transformers embedding service with lazy thread-safe loading.
    In offline test environments where `RESEARCHIQ_TEST_EMBEDDINGS=1` is explicitly set,
    uses deterministic character n-gram projection so test suites run without network download.
    """

    def __init__(self) -> None:
        self._model = None
        self._lock = Lock()
        self._mode = "uninitialized"
        self._error: str | None = None

    def _load_model(self):
        if self._model is not None or self._mode == "deterministic_test":
            return

        with self._lock:
            if self._model is not None or self._mode == "deterministic_test":
                return

            if os.getenv("RESEARCHIQ_TEST_EMBEDDINGS") == "1":
                self._mode = "deterministic_test"
                return

            settings = get_settings()
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(settings.embedding_model)
                self._mode = "sentence_transformers"
                self._error = None
                logger.info("Loaded SentenceTransformer model: %s", settings.embedding_model)
            except Exception as exc:
                self._error = str(exc)
                logger.warning(
                    "Could not load SentenceTransformer '%s': %s. "
                    "Falling back to deterministic local projection so non-network tests can proceed.",
                    settings.embedding_model,
                    exc,
                )
                self._mode = "local_projection_fallback"

    @staticmethod
    def _deterministic_embed(texts: List[str], dim: int = 384) -> List[List[float]]:
        vectors: List[List[float]] = []
        for text in texts:
            vec = [0.0] * dim
            tokens = [t for t in text.lower().split() if t]
            if not tokens:
                vec[0] = 1.0
                vectors.append(vec)
                continue
            for tok in tokens:
                # Word + character 3-gram hashing into 384 dims
                grams = [tok] + [tok[i : i + 3] for i in range(max(1, len(tok) - 2))]
                for gram in grams:
                    digest = hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest()
                    bucket = int.from_bytes(digest[:4], "little") % dim
                    sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                    vec[bucket] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        self._load_model()
        if self._model is not None:
            arr = self._model.encode(texts, normalize_embeddings=True)
            return [row.tolist() for row in arr]
        return self._deterministic_embed(texts)

    def embed_query(self, query: str) -> List[float]:
        return self.embed_texts([query])[0]

    def status(self) -> dict:
        settings = get_settings()
        return {
            "model": settings.embedding_model,
            "mode": self._mode,
            "error": self._error,
        }


embedding_service = EmbeddingService()
