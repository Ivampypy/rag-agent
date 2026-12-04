"""Векторные хранилища: фабрика и реализации."""

from __future__ import annotations

from pathlib import Path

from ..config import VectorStoreSettings
from .base import SearchHit, VectorRecord, VectorStore, VectorStoreError
from .memory_store import MemoryVectorStore

__all__ = [
    "MemoryVectorStore",
    "SearchHit",
    "VectorRecord",
    "VectorStore",
    "VectorStoreError",
    "build_vector_store",
]


def build_vector_store(settings: VectorStoreSettings, path: Path | str) -> VectorStore:
    """Собрать хранилище по настройкам ``[vectorstore]``."""
    provider = settings.provider.lower()

    if provider == "chroma":
        from .chroma_store import ChromaVectorStore

        return ChromaVectorStore(
            path,
            collection=settings.collection,
            distance=settings.distance,
        )
    if provider in {"memory", "inmemory"}:
        return MemoryVectorStore(collection=settings.collection)

    raise VectorStoreError(
        f"Неизвестный provider хранилища: '{settings.provider}'. Доступно: chroma, memory"
    )
