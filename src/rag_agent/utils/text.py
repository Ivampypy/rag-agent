"""Нормализация текста перед нарезкой на чанки.

Всё, что попадает в индекс, проходит через :func:`clean_text`:
юникод-нормализация, единые переводы строк, удаление управляющих
символов и схлопывание лишних пробелов/пустых строк.
"""

from __future__ import annotations

import re
import unicodedata

_HORIZONTAL_SPACE = re.compile(r"[ \t\u00a0\u2007\u202f]+")
_TOO_MANY_NEWLINES = re.compile(r"\n{3,}")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_FORMAT_CHARS = re.compile(r"[\u00ad\u200b-\u200f\u202a-\u202e\u2060\ufeff]")


def clean_text(value: str) -> str:
    """Привести сырой текст документа к виду, готовому для чанкинга."""
    if not isinstance(value, str):
        raise TypeError(f"clean_text ожидает str, получено {type(value).__name__}")

    text = unicodedata.normalize("NFC", value)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHARS.sub("", text)
    text = _FORMAT_CHARS.sub("", text)

    lines = [_HORIZONTAL_SPACE.sub(" ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = _TOO_MANY_NEWLINES.sub("\n\n", text)
    return text.strip()


def count_words(text: str) -> int:
    """Грубая оценка числа слов — нужна для статистики парсинга."""
    return len(text.split())
