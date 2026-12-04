"""Поиск по индексу: вопрос -> вектор -> ближайшие чанки."""

from __future__ import annotations

from dataclasses import dataclass

from ..config import Settings
from ..embeddings import Embedder, build_embedder
from ..vectorstore import SearchHit, VectorStore, build_vector_store


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """Найденный чанк в удобном для агента виде."""

    chunk_id: str
    doc_id: str
    text: str
    score: float
    source: str

    @classmethod
    def from_hit(cls, hit: SearchHit) -> "RetrievedChunk":
        metadata = hit.metadata or {}
        return cls(
            chunk_id=hit.id,
            doc_id=str(metadata.get("doc_id", "")),
            text=hit.text,
            score=hit.score,
            source=str(metadata.get("source", "")),
        )


class Retriever:
    """Обёртка «текст запроса -> ранжированные чанки»."""

    def __init__(
        self,
        settings: Settings,
        *,
        embedder: Embedder | None = None,
        store: VectorStore | None = None,
    ) -> None:
        self.settings = settings
        self._embedder = embedder
        self._store = store

    @property
    def embedder(self) -> Embedder:
        if self._embedder is None:
            self._embedder = build_embedder(self.settings.embeddings)
        return self._embedder

    @property
    def store(self) -> VectorStore:
        if self._store is None:
            self._store = build_vector_store(
                self.settings.vectorstore,
                self.settings.paths.chroma,
            )
        return self._store

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        where: dict | None = None,
    ) -> list[RetrievedChunk]:
        if not query.strip():
            return []
        vector = self.embedder.embed([query])[0]
        hits = self.store.query(vector, top_k=top_k, where=where)
        return [RetrievedChunk.from_hit(hit) for hit in hits]

    def close(self) -> None:
        if self._store is not None:
            self._store.close()


__all__ = ["RetrievedChunk", "Retriever"]
