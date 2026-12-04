"""Хранилище в памяти — для тестов и сухого прогона без ChromaDB."""

from __future__ import annotations

import math
from typing import Any, Sequence

from .base import SearchHit, VectorRecord


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right))
    norm_left = math.sqrt(sum(a * a for a in left))
    norm_right = math.sqrt(sum(b * b for b in right))
    if norm_left == 0.0 or norm_right == 0.0:
        return 0.0
    return dot / (norm_left * norm_right)


def _matches(metadata: dict[str, Any], where: dict[str, Any]) -> bool:
    return all(metadata.get(key) == value for key, value in where.items())


class MemoryVectorStore:
    """Простое in-memory хранилище с честным косинусным поиском."""

    def __init__(self, collection: str = "memory") -> None:
        self.collection = collection
        self._records: dict[str, VectorRecord] = {}

    def upsert(self, records: Sequence[VectorRecord]) -> int:
        for record in records:
            self._records[record.id] = record
        return len(records)

    def query(
        self,
        vector: Sequence[float],
        *,
        top_k: int = 5,
        where: dict[str, Any] | None = None,
    ) -> list[SearchHit]:
        candidates = [
            record
            for record in self._records.values()
            if where is None or _matches(record.metadata, where)
        ]
        scored = [
            SearchHit(
                id=record.id,
                text=record.text,
                score=_cosine(vector, record.vector),
                metadata=dict(record.metadata),
            )
            for record in candidates
        ]
        scored.sort(key=lambda hit: hit.score, reverse=True)
        return scored[:top_k]

    def count(self) -> int:
        return len(self._records)

    def reset(self) -> None:
        self._records.clear()

    def close(self) -> None:
        self._records.clear()
