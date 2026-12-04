"""Загрузчик документов: обход ``data/raw`` -> парсинг -> JSONL.

Результат — нормализованный текст, который на следующем шаге режется
на чанки и уходит в ChromaDB. Здесь же считается стабильный ``doc_id``
и хэш содержимого, чтобы позже можно было индексировать инкрементально.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from ..config import Settings
from ..utils.paths import ensure_dir
from ..utils.text import count_words
from .parsers import parse_file
from .parsers.base import ParseError


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass(slots=True)
class ParsedDocument:
    """Один разобранный документ, готовый к нарезке на чанки."""

    doc_id: str
    source: Path
    relative_source: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def chars(self) -> int:
        return len(self.text)

    @property
    def words(self) -> int:
        return count_words(self.text)

    def to_record(self) -> dict[str, Any]:
        """Сериализуемое представление для JSONL."""
        record: dict[str, Any] = dict(self.metadata)
        record.update(
            {
                "doc_id": self.doc_id,
                "source": self.relative_source,
                "text": self.text,
            }
        )
        return record


class DocumentLoader:
    """Обходит каталог с исходниками и превращает файлы в :class:`ParsedDocument`."""

    def __init__(self, settings: Settings, raw_dir: Path | str | None = None) -> None:
        self.settings = settings
        self.raw_dir = Path(raw_dir).resolve() if raw_dir is not None else settings.paths.raw

    # ------------------------------------------------------------------ обход
    def iter_files(self) -> Iterator[Path]:
        """Все подходящие файлы внутри ``raw`` (рекурсивно, по алфавиту)."""
        if not self.raw_dir.exists():
            return
        allowed = self.settings.ingestion.allowed_suffixes
        for path in sorted(self.raw_dir.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix.lower() not in allowed:
                continue
            if self.settings.ingestion.skip_hidden and self._is_hidden(path):
                continue
            yield path

    def _is_hidden(self, path: Path) -> bool:
        try:
            relative = path.relative_to(self.raw_dir)
        except ValueError:
            return False
        return any(part.startswith(".") for part in relative.parts)

    def _relative_name(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.raw_dir).as_posix()
        except ValueError:
            return path.resolve().as_posix()

    # ---------------------------------------------------------------- парсинг
    def load_file(self, path: Path | str) -> ParsedDocument:
        """Разобрать один файл (без обхода каталога)."""
        target = Path(path)
        stat = target.stat()
        limit = self.settings.ingestion.max_file_size_bytes
        if stat.st_size > limit:
            raise ParseError(
                f"{target.name}: размер {stat.st_size / 1024 / 1024:.1f} МБ "
                f"больше лимита {self.settings.ingestion.max_file_size_mb} МБ"
            )

        text = parse_file(target, self.settings.ingestion)
        relative = self._relative_name(target)
        metadata: dict[str, Any] = {
            "suffix": target.suffix.lower(),
            "size_bytes": stat.st_size,
            "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(
                timespec="seconds"
            ),
            "content_sha256": _sha256(text),
            "chars": len(text),
            "words": count_words(text),
            "ingested_at": _utc_now(),
        }
        return ParsedDocument(
            doc_id=_sha256(relative)[:16],
            source=target,
            relative_source=relative,
            text=text,
            metadata=metadata,
        )

    def load_all(self) -> tuple[list[ParsedDocument], list[tuple[Path, str]]]:
        """Разобрать весь ``raw``.

        :return: (успешные документы, список ошибок ``(путь, текст ошибки)``).
        """
        documents: list[ParsedDocument] = []
        errors: list[tuple[Path, str]] = []
        for path in self.iter_files():
            try:
                documents.append(self.load_file(path))
            except ParseError as exc:
                errors.append((path, str(exc)))
            except OSError as exc:
                errors.append((path, f"ошибка чтения: {exc}"))
        return documents, errors

    # --------------------------------------------------------------- экспорт
    def export_jsonl(
        self,
        documents: list[ParsedDocument],
        output: Path | str | None = None,
    ) -> Path:
        """Записать документы в JSONL (по одному на строку)."""
        target = Path(output) if output is not None else self.settings.paths.parsed_output
        ensure_dir(target.parent)
        with target.open("w", encoding="utf-8", newline="\n") as handle:
            for document in documents:
                handle.write(json.dumps(document.to_record(), ensure_ascii=False) + "\n")
        return target


__all__ = ["DocumentLoader", "ParsedDocument"]
