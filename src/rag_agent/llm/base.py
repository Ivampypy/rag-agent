"""Контракт локальной языковой модели."""

from __future__ import annotations

from typing import Any, Protocol, Sequence, TypedDict, runtime_checkable


class Message(TypedDict):
    role: str  # system | user | assistant
    content: str


class LLMError(RuntimeError):
    """Модель недоступна или вернула ошибку."""


@runtime_checkable
class LLMClient(Protocol):
    """Минимальный интерфейс чата: сообщения на вход, текст на выход."""

    @property
    def model_name(self) -> str: ...

    def chat(
        self,
        messages: Sequence[Message],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        num_ctx: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> str: ...
