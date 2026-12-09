"""Multilingual sentence embedding service with graceful CPU fallback."""

from __future__ import annotations

import logging
import os
from collections import OrderedDict
from threading import Lock
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer

from backend.app.config import settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Encodes multilingual text into L2-normalized vectors for classification and similarity."""

    _CACHE_MAX_SIZE = 4096

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or settings.embedding_model_name
        self._st_model: Any | None = None
        self._load_attempted = False
        self._lock = Lock()
        self._cache_lock = Lock()
        self._vec_cache: OrderedDict[tuple[str, str], np.ndarray] = OrderedDict()
        self._fallback_vectorizer = HashingVectorizer(
            n_features=384,
            analyzer="char_wb",
            ngram_range=(3, 5),
            alternate_sign=False,
            norm="l2",
        )
        self.active_backend = "hashing-char-fallback"

    def _ensure_model(self) -> None:
        if self._load_attempted:
            return
        with self._lock:
            if self._load_attempted:
                return
            self._load_attempted = True
            if os.getenv("VYORA_OFFLINE_EMBEDDINGS") == "1":
                self._st_model = None
                self.active_backend = "hashing-char-fallback"
                return
            try:
                from sentence_transformers import SentenceTransformer

                try:
                    self._st_model = SentenceTransformer(
                        self.model_name, device="cpu", local_files_only=True
                    )
                except Exception:
                    self._st_model = SentenceTransformer(self.model_name, device="cpu")
                self.active_backend = f"sentence-transformers/{self.model_name}"
                logger.info("Loaded multilingual embedding model: %s", self.active_backend)
            except Exception as exc:  # pragma: no cover - environment dependent
                logger.warning(
                    "Falling back to deterministic char-ngram hashing embeddings (%s).",
                    type(exc).__name__,
                )
                self._st_model = None
                self.active_backend = "hashing-char-fallback"

    def _encode_uncached(self, texts: list[str]) -> np.ndarray:
        if self._st_model is not None:
            vectors = self._st_model.encode(
                texts,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            return np.asarray(vectors, dtype=np.float32)

        sparse = self._fallback_vectorizer.transform(texts)
        dense = sparse.toarray().astype(np.float32)
        norms = np.linalg.norm(dense, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        return dense / norms

    def encode(self, texts: list[str], *, try_transformer: bool = True) -> np.ndarray:
        """Return float32 L2-normalized embeddings of shape (len(texts), dim)."""
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)

        if try_transformer:
            self._ensure_model()

        backend_key = self.active_backend
        results: list[np.ndarray | None] = [None] * len(texts)
        missing_indices: list[int] = []
        missing_texts: list[str] = []
        seen_missing: dict[str, int] = {}

        with self._cache_lock:
            for idx, txt in enumerate(texts):
                key = (backend_key, txt)
                cached = self._vec_cache.get(key)
                if cached is not None:
                    self._vec_cache.move_to_end(key)
                    results[idx] = cached
                elif txt not in seen_missing:
                    seen_missing[txt] = len(missing_texts)
                    missing_texts.append(txt)
                    missing_indices.append(idx)
                else:
                    missing_indices.append(idx)

        if missing_texts:
            computed = self._encode_uncached(missing_texts)
            with self._cache_lock:
                for txt_idx, txt in enumerate(missing_texts):
                    vec = computed[txt_idx]
                    key = (backend_key, txt)
                    self._vec_cache[key] = vec
                    self._vec_cache.move_to_end(key)
                    if len(self._vec_cache) > self._CACHE_MAX_SIZE:
                        self._vec_cache.popitem(last=False)

            for idx in missing_indices:
                results[idx] = computed[seen_missing[texts[idx]]]

        return np.vstack([vec for vec in results if vec is not None]).astype(np.float32)

    def warm_up(self, sample_texts: list[str] | None = None) -> None:
        """Preload embedding model and warm vector cache for low-latency submissions."""
        if os.getenv("VYORA_OFFLINE_EMBEDDINGS") == "1":
            return
        self._ensure_model()
        texts = [t for t in (sample_texts or ["warmup grievance text"]) if t]
        if texts:
            self.encode(texts, try_transformer=True)


_embedding_service: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    """Return singleton EmbeddingService instance."""
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    return _embedding_service

