"""Нарезка нормализованного текста на чанки.

Задача этапа: превратить длинный документ в куски размером примерно
``chunk_size`` символов с перекрытием ``chunk_overlap`` так, чтобы границы
по возможности попадали на абзацы/строки/предложения, а не рвали слова.

Гарантии:
* каждый чанк — подстрока исходного текста (``text[start_char:end_char]``);
* чанки идут по тексту по возрастанию, перекрытие берётся из конца
  предыдущего чанка и не выходит за его начало;
* чанк не длиннее ``chunk_size`` + ``chunk_overlap``;
* ``chunk_id`` детерминирован: ``doc_id:index``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

from ..config import ChunkingSettings
from ..utils.text import count_words


@dataclass(frozen=True, slots=True)
class Chunk:
    """Один кусок документа, готовый к эмбеддингу."""

    chunk_id: str
    doc_id: str
    index: int
    text: str
    start_char: int
    end_char: int
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def chars(self) -> int:
        return len(self.text)

    @property
    def words(self) -> int:
        return count_words(self.text)

    def to_record(self) -> dict[str, Any]:
        record: dict[str, Any] = dict(self.metadata)
        record.update(
            {
                "chunk_id": self.chunk_id,
                "doc_id": self.doc_id,
                "index": self.index,
                "text": self.text,
                "start_char": self.start_char,
                "end_char": self.end_char,
                "chars": self.chars,
                "words": self.words,
            }
        )
        return record


class TextSplitter:
    """Рекурсивный сплиттер с перекрытием."""

    def __init__(self, settings: ChunkingSettings) -> None:
        self.size = settings.chunk_size
        self.overlap = settings.chunk_overlap
        self.separators = settings.separators

    # ------------------------------------------------------------------ API
    def split(self, text: str) -> list[tuple[str, int, int]]:
        """Нарезать текст. Возвращает ``(текст чанка, start, end)``."""
        if not text or not text.strip():
            return []

        pieces = self._split_span(text, 0, len(text), self.separators)
        spans = self._merge(pieces)
        return self._apply_overlap(text, spans)

    # ------------------------------------------------------------- внутренности
    def _split_span(
        self,
        text: str,
        start: int,
        end: int,
        separators: Sequence[str],
    ) -> list[tuple[int, int]]:
        """Рекурсивно разбить отрезок на части не длиннее ``size``."""
        if end - start <= self.size:
            return [(start, end)]

        for position, separator in enumerate(separators):
            if separator and text.find(separator, start, end) != -1:
                parts: list[tuple[int, int]] = []
                cursor = start
                while cursor < end:
                    found = text.find(separator, cursor, end)
                    if found == -1:
                        parts.append((cursor, end))
                        break
                    cut = found + len(separator)
                    parts.append((cursor, cut))
                    cursor = cut
                result: list[tuple[int, int]] = []
                rest = separators[position + 1 :]
                for part_start, part_end in parts:
                    result.extend(self._split_span(text, part_start, part_end, rest))
                return result

        # Ни один разделитель не найден — режем по размеру, стараясь не рвать слово.
        result = []
        cursor = start
        while cursor < end:
            limit = min(cursor + self.size, end)
            if limit < end:
                space = text.rfind(" ", cursor, limit)
                if space > cursor + self.size // 2:
                    limit = space + 1
            result.append((cursor, limit))
            cursor = limit
        return result

    def _merge(self, pieces: list[tuple[int, int]]) -> list[tuple[int, int]]:
        """Склеить мелкие части в чанки, пока влезают в ``size``."""
        if not pieces:
            return []

        chunks: list[tuple[int, int]] = []
        current_start, current_end = pieces[0]
        for piece_start, piece_end in pieces[1:]:
            if piece_end - current_start <= self.size:
                current_end = piece_end
            else:
                chunks.append((current_start, current_end))
                current_start, current_end = piece_start, piece_end
        chunks.append((current_start, current_end))
        return chunks

    def _apply_overlap(
        self,
        text: str,
        spans: list[tuple[int, int]],
    ) -> list[tuple[str, int, int]]:
        """Расширить каждый чанк влево на ``overlap`` символов."""
        if not spans:
            return []

        result: list[tuple[str, int, int]] = []
        previous_start = spans[0][0]
        for position, (start, end) in enumerate(spans):
            if position > 0 and self.overlap > 0:
                start = max(start - self.overlap, previous_start, 0)
                # Не начинать чанк с середины слова.
                if start > 0 and text[start - 1].isalnum() and text[start].isalnum():
                    space = text.find(" ", start, min(start + 20, end))
                    if space != -1:
                        start = space + 1
            result.append((text[start:end], start, end))
            previous_start = spans[position][0]
        return result


def chunk_document(
    doc_id: str,
    text: str,
    *,
    source: str | None = None,
    metadata: Mapping[str, Any] | None = None,
    settings: ChunkingSettings | None = None,
) -> list[Chunk]:
    """Нарезать один документ на чанки с полными метаданными."""
    splitter = TextSplitter(settings or ChunkingSettings())
    base = dict(metadata or {})
    if source is not None:
        base.setdefault("source", source)

    chunks: list[Chunk] = []
    for index, (chunk_text, start, end) in enumerate(splitter.split(text)):
        chunk_metadata = dict(base)
        chunk_metadata.update(
            {
                "chunk_index": index,
                "start_char": start,
                "end_char": end,
                "chars": len(chunk_text),
                "words": count_words(chunk_text),
            }
        )
        chunks.append(
            Chunk(
                chunk_id=f"{doc_id}:{index:05d}",
                doc_id=doc_id,
                index=index,
                text=chunk_text,
                start_char=start,
                end_char=end,
                metadata=chunk_metadata,
            )
        )
    return chunks


def chunk_documents(
    documents: Iterable[Any],
    settings: ChunkingSettings | None = None,
) -> list[Chunk]:
    """Нарезать пачку документов.

    Принимает объекты с полями ``doc_id``, ``text``, ``relative_source``,
    ``metadata`` (как :class:`rag_agent.ingestion.loader.ParsedDocument`)
    или обычные словари из ``documents.jsonl``.
    """
    result: list[Chunk] = []
    for document in documents:
        if isinstance(document, Mapping):
            doc_id = str(document["doc_id"])
            text = str(document["text"])
            source = str(document.get("source", ""))
            metadata = {
                key: value
                for key, value in document.items()
                if key not in {"doc_id", "text"}
            }
        else:
            doc_id = document.doc_id
            text = document.text
            source = getattr(document, "relative_source", "")
            metadata = dict(getattr(document, "metadata", {}))

        result.extend(
            chunk_document(
                doc_id,
                text,
                source=source,
                metadata=metadata,
                settings=settings,
            )
        )
    return result


__all__ = ["Chunk", "TextSplitter", "chunk_document", "chunk_documents"]
