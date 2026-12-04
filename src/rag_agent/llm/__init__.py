"""Локальные языковые модели: фабрика и клиенты."""

from __future__ import annotations

from ..config import LLMSettings
from .base import LLMClient, LLMError, Message
from .ollama_client import OllamaClient
from .openai_client import OpenAICompatibleClient

__all__ = [
    "LLMClient",
    "LLMError",
    "Message",
    "OllamaClient",
    "OpenAICompatibleClient",
    "build_llm",
]


def build_llm(settings: LLMSettings) -> LLMClient:
    """Собрать клиента по настройкам ``[llm]``.

    Провайдеры ``llama.cpp``, ``sglang``, ``vllm`` и ``openai`` ходят по
    протоколу OpenAI Chat Completions (разные серверы, один API).
    """
    provider = settings.provider.lower()

    if provider in {"llama.cpp", "llamacpp", "llama-server", "llama_server", "sglang", "vllm", "openai"}:
        return OpenAICompatibleClient(
            settings.model,
            base_url=settings.base_url,
            api_key=settings.api_key,
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
            timeout_seconds=settings.timeout_seconds,
            reasoning=settings.reasoning,
        )
    if provider == "ollama":
        return OllamaClient(
            settings.model,
            base_url=settings.base_url,
            temperature=settings.temperature,
            num_ctx=settings.num_ctx,
            max_tokens=settings.max_tokens,
            timeout_seconds=settings.timeout_seconds,
        )

    raise LLMError(
        f"Неизвестный provider LLM: '{settings.provider}'. "
        "Доступно: llama.cpp, sglang, vllm, openai, ollama"
    )
