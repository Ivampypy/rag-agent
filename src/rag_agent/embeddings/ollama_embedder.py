"""Эмбеддинги через локальный Ollama (http://127.0.0.1:11434).

Никакого внешнего API: Ollama крутится на той же машине, сеть наружу не нужна.
Модель по умолчанию — ``bge-m3`` (многоязычная, хорошо держит русский).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Sequence

from .base import EmbeddingError, Embedder


class OllamaEmbedder(Embedder):
    def __init__(
        self,
        model: str = "bge-m3",
        *,
        dimension: int = 1024,
        base_url: str = "http://127.0.0.1:11434",
        timeout_seconds: int = 120,
    ) -> None:
        self._model = model
        self._dimension = dimension
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []

        payload = json.dumps({"model": self._model, "input": list(texts)}).encode("utf-8")
        request = urllib.request.Request(
            f"{self._base_url}/api/embed",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                data: dict[str, Any] = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise EmbeddingError(
                f"Ollama вернула HTTP {exc.code} для модели '{self._model}'. "
                f"Проверь, что модель скачана: ollama pull {self._model}. Ответ: {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise EmbeddingError(
                f"Ollama недоступна по {self._base_url}: {exc.reason}. "
                "Запусти 'ollama serve' и проверь base_url в конфиге."
            ) from exc

        vectors = data.get("embeddings")
        if not isinstance(vectors, list) or not vectors:
            raise EmbeddingError(f"Ollama вернула неожиданный ответ: {str(data)[:300]}")

        result: list[list[float]] = []
        for vector in vectors:
            values = [float(value) for value in vector]
            if len(values) != self._dimension:
                raise EmbeddingError(
                    f"Модель '{self._model}' вернула вектор размерности {len(values)}, "
                    f"а в конфиге указано {self._dimension}. Поправь [embeddings].dimension."
                )
            result.append(values)
        return result
