"""Контракт модели эмбеддингов."""

from __future__ import annotations

from typing import Protocol, Sequence, runtime_checkable


class EmbeddingError(RuntimeError):
    """Модель эмбеддингов недоступна или вернула ошибку."""


@runtime_checkable
class Embedder(Protocol):
    """Модель, которая превращает тексты в векторы."""

    @property
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...
