"""Клиент OpenAI-совместимого сервера: llama.cpp, SGLang, vLLM.

GigaChat 4 — новая архитектура (GatedDeltaNet + DSA), её пока не знает движок
Ollama. Зато её отдаёт ``llama-server`` из llama.cpp по адресу
``http://127.0.0.1:8080/v1`` — это тот же протокол Chat Completions, что у OpenAI.

Сеть наружу не нужна: сервер локальный.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Sequence

from .base import LLMError, Message


class OpenAICompatibleClient:
    def __init__(
        self,
        model: str,
        *,
        base_url: str = "http://127.0.0.1:8080/v1",
        api_key: str = "local",
        temperature: float = 0.2,
        max_tokens: int = 1024,
        timeout_seconds: int = 180,
        reasoning: bool | None = False,
        extra_body: dict[str, Any] | None = None,
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._timeout = timeout_seconds
        self._reasoning = reasoning
        self._extra_body = dict(extra_body or {})

    @property
    def model_name(self) -> str:
        return self._model

    def build_payload(
        self,
        messages: Sequence[Message],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        num_ctx: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Собрать тело запроса (вынесено отдельно ради тестов)."""
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": list(messages),
            "temperature": temperature if temperature is not None else self._temperature,
            "max_tokens": max_tokens if max_tokens is not None else self._max_tokens,
            "stream": False,
        }
        if self._reasoning is not None:
            # GigaChat 4: False — instant-режим, True — режим рассуждений.
            payload["chat_template_kwargs"] = {"reasoning": self._reasoning}
        # num_ctx сюда не передаётся: размер контекста задаётся флагом -c
        # при запуске llama-server (см. scripts/serve_llm.ps1).
        payload.update(self._extra_body)
        payload.update(options or {})
        return payload

    def chat(
        self,
        messages: Sequence[Message],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        num_ctx: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> str:
        payload = self.build_payload(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            num_ctx=num_ctx,
            options=options,
        )
        request = urllib.request.Request(
            f"{self._base_url}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                data: dict[str, Any] = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:400]
            raise LLMError(
                f"Сервер вернул HTTP {exc.code} для модели '{self._model}': {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise LLMError(
                f"LLM-сервер недоступен по {self._base_url}: {exc.reason}. "
                "Запусти scripts/serve_llm.ps1 (llama-server) или укажи другой base_url."
            ) from exc
        except TimeoutError as exc:
            raise LLMError(
                f"LLM-сервер не ответил за {self._timeout} с (модель '{self._model}')"
            ) from exc

        choices = data.get("choices") or []
        if not choices:
            raise LLMError(f"Неожиданный ответ сервера: {str(data)[:300]}")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if not isinstance(content, str):
            raise LLMError(f"В ответе нет текста: {str(data)[:300]}")
        return content.strip()
