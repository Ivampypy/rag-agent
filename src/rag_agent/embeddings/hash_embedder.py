"""Детерминированный «игрушечный» эмбеддер без внешних зависимостей.

Нужен для тестов и для запуска пайплайна на машине, где ещё не скачана
настоящая модель. Качество поиска низкое: это мешок хэшей слов,
а не обученная модель. В прод его ставить нельзя — только ``provider = "hash"``.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Sequence

from .base import Embedder

_TOKEN = re.compile(r"[0-9a-zа-яё]+", re.IGNORECASE)


class HashEmbedder(Embedder):
    """Хэширует слова в фиксированное число измерений и нормализует вектор."""

    def __init__(self, dimension: int = 256, model_name: str = "hash-bow") -> None:
        if dimension <= 0:
            raise ValueError("dimension должен быть больше нуля")
        self._dimension = dimension
        self._model_name = model_name

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self._dimension
        for token in _TOKEN.findall(text.lower()):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            bucket = int.from_bytes(digest[:4], "little") % self._dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[bucket] += sign

        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:
            return vector
        return [value / norm for value in vector]
