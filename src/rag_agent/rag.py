"""Связка RAG: вопрос -> поиск -> промпт -> локальная модель -> ответ.

Это единственное место, где встречаются Retriever и LLMClient. Персонаж
(AgentPresence) получает уже готовый текст и просто показывает его.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import Settings
from .indexing import RetrievedChunk, Retriever
from .llm import LLMClient, LLMError, build_llm
from .prompts import NO_CONTEXT_ANSWER, build_messages


@dataclass(frozen=True, slots=True)
class Answer:
    """Ответ агента вместе с источниками."""

    text: str
    sources: list[RetrievedChunk] = field(default_factory=list)
    question: str = ""
    used_chunks: int = 0

    @property
    def has_context(self) -> bool:
        return self.used_chunks > 0

    def source_lines(self) -> list[str]:
        return [
            f"[{index}] {chunk.source} (близость {chunk.score:.2f})"
            for index, chunk in enumerate(self.sources, start=1)
        ]


class RagAgent:
    """Ответы по документам пользователя."""

    def __init__(
        self,
        settings: Settings,
        *,
        retriever: Retriever | None = None,
        llm: LLMClient | None = None,
    ) -> None:
        self.settings = settings
        self._retriever = retriever
        self._llm = llm

    @property
    def retriever(self) -> Retriever:
        if self._retriever is None:
            self._retriever = Retriever(self.settings)
        return self._retriever

    @property
    def llm(self) -> LLMClient:
        if self._llm is None:
            self._llm = build_llm(self.settings.llm)
        return self._llm

    def answer(
        self,
        question: str,
        *,
        top_k: int = 5,
        max_context_chars: int = 6000,
    ) -> Answer:
        """Найти фрагменты и ответить по ним.

        Если ничего не найдено — модель не вызывается: это экономит
        секунды и не даёт ей «додумать» ответ.
        """
        cleaned = question.strip()
        if not cleaned:
            raise ValueError("Пустой вопрос")

        chunks = self.retriever.search(cleaned, top_k=top_k)
        if not chunks:
            return Answer(text=NO_CONTEXT_ANSWER, sources=[], question=cleaned, used_chunks=0)

        messages = build_messages(
            cleaned,
            chunks,
            max_context_chars=max_context_chars,
        )
        text = self.llm.chat(messages)
        return Answer(
            text=text,
            sources=list(chunks),
            question=cleaned,
            used_chunks=len(chunks),
        )

    def close(self) -> None:
        if self._retriever is not None:
            self._retriever.close()


__all__ = ["Answer", "LLMError", "RagAgent"]
