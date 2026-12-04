"""Модели эмбеддингов: фабрика и реализации."""

from __future__ import annotations

from ..config import EmbeddingsSettings
from .base import EmbeddingError, Embedder
from .hash_embedder import HashEmbedder
from .ollama_embedder import OllamaEmbedder
from .sentence_transformer_embedder import SentenceTransformerEmbedder

__all__ = [
    "Embedder",
    "EmbeddingError",
    "HashEmbedder",
    "OllamaEmbedder",
    "SentenceTransformerEmbedder",
    "build_embedder",
]


def build_embedder(settings: EmbeddingsSettings) -> Embedder:
    """Собрать модель по настройкам ``[embeddings]``."""
    provider = settings.provider.lower()

    if provider in {"ollama", "local"}:
        return OllamaEmbedder(
            settings.model,
            dimension=settings.dimension,
            base_url=settings.base_url,
        )
    if provider in {"sentence-transformers", "st", "transformers"}:
        return SentenceTransformerEmbedder(settings.model, dimension=settings.dimension)
    if provider == "hash":
        return HashEmbedder(settings.dimension, model_name=settings.model)

    raise EmbeddingError(
        f"Неизвестный provider эмбеддингов: '{settings.provider}'. "
        "Доступно: ollama, sentence-transformers, hash"
    )
