"""Сборка промпта для RAG-ответа.

Промпт жёстко ограничивает модель контекстом документов: агент не должен
додумывать факты, которых нет в найденных чанках.
"""

from __future__ import annotations

from typing import Any, Sequence

from ..llm.base import Message

SYSTEM_PROMPT = """\
Ты — локальный ассистент по документам пользователя. Работаешь офлайн, без интернета.

Правила:
1. Отвечай ТОЛЬКО на основе фрагментов документов в блоке «Контекст».
2. Если в контексте нет ответа — так и скажи: «В документах этого нет». Не выдумывай.
3. После утверждения указывай источник в квадратных скобках: [1], [2].
4. Отвечай по-русски, кратко и по делу. Не пересказывай весь контекст.
5. Если фрагменты противоречат друг другу — покажи оба варианта и укажи источники.
"""

NO_CONTEXT_ANSWER = "В документах этого нет — не нашёл подходящих фрагментов."


def format_source(index: int, chunk: Any) -> str:
    """Подпись источника: номер, файл, оценка близости."""
    source = getattr(chunk, "source", "") or "неизвестный файл"
    score = getattr(chunk, "score", None)
    suffix = f", близость {score:.2f}" if isinstance(score, float) else ""
    return f"[{index}] {source}{suffix}"


def build_context(chunks: Sequence[Any], *, max_chars: int | None = None) -> str:
    """Собрать блок контекста с нумерацией фрагментов.

    :param max_chars: обрезать контекст, чтобы не переполнить окно модели.
    """
    parts: list[str] = []
    used = 0
    for index, chunk in enumerate(chunks, start=1):
        text = (getattr(chunk, "text", "") or "").strip()
        if not text:
            continue
        header = format_source(index, chunk)
        block = f"{header}\n{text}"

        if not parts:
            # Первый фрагмент нужен всегда: без него модель не на что опереться.
            # Если он сам больше лимита — обрезаем, но включаем.
            if max_chars is not None and len(block) > max_chars:
                block = block[: max(0, max_chars)]
            parts.append(block)
            used = len(block)
            continue

        if max_chars is not None and used + 2 + len(block) > max_chars:
            break
        parts.append(block)
        used += 2 + len(block)
    return "\n\n".join(parts)


def build_messages(
    question: str,
    chunks: Sequence[Any],
    *,
    max_context_chars: int | None = None,
) -> list[Message]:
    """Собрать сообщения для чата: system + контекст + вопрос."""
    context = build_context(chunks, max_chars=max_context_chars)
    user = f"Контекст:\n{context}\n\nВопрос: {question.strip()}" if context else question.strip()
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


__all__ = [
    "NO_CONTEXT_ANSWER",
    "SYSTEM_PROMPT",
    "build_context",
    "build_messages",
    "format_source",
]
