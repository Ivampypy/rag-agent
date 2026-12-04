"""Контракт векторного хранилища."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, Sequence, runtime_checkable


class VectorStoreError(RuntimeError):
    """Хранилище недоступно или вернуло ошибку."""


@dataclass(frozen=True, slots=True)
class VectorRecord:
    """Один чанк вместе с его вектором."""

    id: str
    text: str
    vector: list[float]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SearchHit:
    """Результат поиска: чем больше ``score``, тем ближе чанк."""

    id: str
    text: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class VectorStore(Protocol):
    """Хранилище «вектор + текст + метаданные» с поиском по косинусу."""

    def upsert(self, records: Sequence[VectorRecord]) -> int: ...

    def query(
        self,
        vector: Sequence[float],
        *,
        top_k: int = 5,
        where: dict[str, Any] | None = None,
    ) -> list[SearchHit]: ...

    def count(self) -> int: ...

    def reset(self) -> None: ...

    def close(self) -> None: ...


def sanitize_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    """Привести метаданные к скалярным типам (требование ChromaDB)."""
    clean: dict[str, Any] = {}
    for key, value in metadata.items():
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            clean[key] = value
        elif isinstance(value, (list, tuple, set)):
            clean[key] = ", ".join(str(item) for item in value)
        else:
            clean[key] = str(value)
    return clean
