"""Клиент локального Ollama (http://127.0.0.1:11434/api/chat).

Сеть наружу не используется: Ollama работает на той же машине, модель
уже лежит на диске. Это единственный «внешний» вызов в системе, и он
замыкается на localhost.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Sequence

from .base import LLMError, Message


class OllamaClient:
    def __init__(
        self,
        model: str,
        *,
        base_url: str = "http://127.0.0.1:11434",
        temperature: float = 0.2,
        num_ctx: int = 8192,
        max_tokens: int = 1024,
        timeout_seconds: int = 180,
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._temperature = temperature
        self._num_ctx = num_ctx
        self._max_tokens = max_tokens
        self._timeout = timeout_seconds

    @property
    def model_name(self) -> str:
        return self._model

    def chat(
        self,
        messages: Sequence[Message],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        num_ctx: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": list(messages),
            "stream": False,
            "options": {
                "temperature": temperature if temperature is not None else self._temperature,
                "num_ctx": num_ctx if num_ctx is not None else self._num_ctx,
                "num_predict": max_tokens if max_tokens is not None else self._max_tokens,
                **(options or {}),
            },
        }

        request = urllib.request.Request(
            f"{self._base_url}/api/chat",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                data: dict[str, Any] = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise LLMError(
                f"Ollama вернула HTTP {exc.code} для модели '{self._model}'. "
                f"Проверь: ollama pull {self._model}. Ответ: {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise LLMError(
                f"Ollama недоступна по {self._base_url}: {exc.reason}. "
                "Запусти 'ollama serve'."
            ) from exc
        except TimeoutError as exc:
            raise LLMError(
                f"Ollama не ответила за {self._timeout} с (модель '{self._model}')"
            ) from exc

        message = data.get("message") or {}
        content = message.get("content")
        if not isinstance(content, str):
            raise LLMError(f"Неожиданный ответ Ollama: {str(data)[:300]}")
        return content.strip()
