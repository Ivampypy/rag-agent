"""Эмбеддинги через sentence-transformers (локальные веса, без сети).

Модель должна быть уже скачана в кэш; например FRIDA от SberDevices
(``ai-forever/FRIDA``, 1536 измерений) отлично работает с русским.
Пакет ставится отдельно: ``pip install -e ".[embeddings]"``.
"""

from __future__ import annotations

from typing import Any, Sequence

from .base import EmbeddingError, Embedder


class SentenceTransformerEmbedder(Embedder):
    def __init__(
        self,
        model: str = "ai-forever/FRIDA",
        *,
        dimension: int = 1536,
        device: str | None = None,
    ) -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - зависит от окружения
            raise EmbeddingError(
                "Не установлен sentence-transformers. "
                'Установи: pip install -e ".[embeddings]"'
            ) from exc

        try:
            self._model = SentenceTransformer(model, device=device)
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingError(
                f"Не удалось загрузить модель '{model}': {exc}. "
                "Проверь, что веса скачаны в кэш HF и путь/имя верны."
            ) from exc

        self._model_name = model
        self._dimension = dimension
        actual = int(self._model.get_sentence_embedding_dimension() or 0)
        if actual and actual != dimension:
            raise EmbeddingError(
                f"Модель '{model}' выдаёт {actual} измерений, а в конфиге {dimension}"
            )

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: Any = self._model.encode(
            list(texts),
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [[float(value) for value in vector] for vector in vectors]
