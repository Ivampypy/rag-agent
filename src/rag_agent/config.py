"""Единая конфигурация проекта.

Все настройки живут в ``config/settings.toml``, а этот модуль:

* находит корень проекта и сам файл конфига;
* превращает относительные пути в абсолютные;
* создаёт рабочие каталоги (``raw``, ``processed``, ``index``, ``chroma`` ...);
* отдаёт остальному коду типизированный объект :class:`Settings`.

Пример::

    from rag_agent.config import get_settings

    settings = get_settings()
    print(settings.paths.raw)      # ...\\data\\raw
    print(settings.paths.chroma)   # ...\\data\\index\\chroma
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from .utils.paths import ensure_dir, find_project_root, resolve_path

DEFAULT_CONFIG_PATH = "config/settings.toml"

# Значения по умолчанию: используются, если ключ отсутствует в settings.toml.
_DEFAULT_PATHS: dict[str, str] = {
    "raw": "data/raw",
    "processed": "data/processed",
    "index": "data/index",
    "chroma": "data/index/chroma",
    "models": "models",
    "logs": "logs",
    "docs": "docs",
    "scripts": "scripts",
    "tests": "tests",
}
_DEFAULT_EXTENSIONS: tuple[str, ...] = (
    ".txt", ".md", ".markdown", ".rst",
    ".csv", ".json", ".jsonl",
    ".html", ".htm", ".xml",
    ".pdf", ".docx", ".xlsx", ".pptx",
)
_DEFAULT_ENCODINGS: tuple[str, ...] = ("utf-8", "utf-8-sig", "cp1251")


@dataclass(frozen=True, slots=True)
class Paths:
    """Закреплённые каталоги проекта. Все пути — абсолютные."""

    root: Path
    config_file: Path
    raw: Path
    processed: Path
    index: Path
    chroma: Path
    models: Path
    logs: Path
    docs: Path
    scripts: Path
    tests: Path
    parsed_output: Path

    def anchors(self) -> dict[str, Path]:
        """Словарь «имя каталога -> путь» — удобно для логов и отладки."""
        return {
            "root": self.root,
            "raw": self.raw,
            "processed": self.processed,
            "index": self.index,
            "chroma": self.chroma,
            "models": self.models,
            "logs": self.logs,
            "docs": self.docs,
            "scripts": self.scripts,
            "tests": self.tests,
        }

    def ensure_dirs(self) -> None:
        """Создать все рабочие каталоги (включая родительские)."""
        for path in (self.raw, self.processed, self.index, self.chroma, self.models, self.logs):
            ensure_dir(path)


@dataclass(frozen=True, slots=True)
class IngestionSettings:
    """Параметры разбора пользовательских документов."""

    extensions: tuple[str, ...] = _DEFAULT_EXTENSIONS
    max_file_size_mb: int = 128
    encodings: tuple[str, ...] = _DEFAULT_ENCODINGS
    skip_hidden: bool = True

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    @property
    def allowed_suffixes(self) -> frozenset[str]:
        return frozenset(suffix.lower() for suffix in self.extensions)


@dataclass(frozen=True, slots=True)
class ChunkingSettings:
    """Параметры нарезки на чанки (используются следующим этапом пайплайна)."""

    chunk_size: int = 800
    chunk_overlap: int = 150
    separators: tuple[str, ...] = ("\n\n", "\n", ". ", " ")

    def __post_init__(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("chunk_size должен быть больше нуля")
        if not 0 <= self.chunk_overlap < self.chunk_size:
            raise ValueError("chunk_overlap должен быть в диапазоне [0, chunk_size)")


@dataclass(frozen=True, slots=True)
class Settings:
    """Полный набор настроек приложения."""

    paths: Paths
    ingestion: IngestionSettings = field(default_factory=IngestionSettings)
    chunking: ChunkingSettings = field(default_factory=ChunkingSettings)
    logging_level: str = "INFO"
    raw: Mapping[str, Any] = field(default_factory=dict)

    def ensure_dirs(self) -> "Settings":
        """Создать каталоги и вернуть себя — удобно в цепочках вызовов."""
        self.paths.ensure_dirs()
        return self


def _as_tuple(value: Any, default: tuple[str, ...]) -> tuple[str, ...]:
    if value is None:
        return default
    if isinstance(value, str):
        return (value,)
    return tuple(str(item) for item in value)


def load_settings(
    config_path: Path | str | None = None,
    *,
    root: Path | str | None = None,
) -> Settings:
    """Загрузить настройки из TOML.

    :param config_path: путь к settings.toml (по умолчанию ``config/settings.toml``).
    :param root: корень проекта; если не задан — ищется автоматически.
    """
    project_root = Path(root).resolve() if root is not None else find_project_root()
    config_file = resolve_path(
        project_root,
        config_path if config_path is not None else DEFAULT_CONFIG_PATH,
        must_exist=True,
    )
    with config_file.open("rb") as handle:
        payload: dict[str, Any] = tomllib.load(handle)

    paths_section = payload.get("paths", {}) or {}
    ingestion_section = payload.get("ingestion", {}) or {}
    chunking_section = payload.get("chunking", {}) or {}
    logging_section = payload.get("logging", {}) or {}

    resolved = {
        name: resolve_path(project_root, paths_section.get(name, default))
        for name, default in _DEFAULT_PATHS.items()
    }
    parsed_output = resolve_path(
        project_root,
        ingestion_section.get("output", "data/processed/documents.jsonl"),
    )

    paths = Paths(
        root=project_root,
        config_file=config_file,
        raw=resolved["raw"],
        processed=resolved["processed"],
        index=resolved["index"],
        chroma=resolved["chroma"],
        models=resolved["models"],
        logs=resolved["logs"],
        docs=resolved["docs"],
        scripts=resolved["scripts"],
        tests=resolved["tests"],
        parsed_output=parsed_output,
    )

    ingestion = IngestionSettings(
        extensions=_as_tuple(ingestion_section.get("extensions"), _DEFAULT_EXTENSIONS),
        max_file_size_mb=int(ingestion_section.get("max_file_size_mb", 128)),
        encodings=_as_tuple(ingestion_section.get("encodings"), _DEFAULT_ENCODINGS),
        skip_hidden=bool(ingestion_section.get("skip_hidden", True)),
    )

    chunking = ChunkingSettings(
        chunk_size=int(chunking_section.get("chunk_size", 800)),
        chunk_overlap=int(chunking_section.get("chunk_overlap", 150)),
        separators=_as_tuple(chunking_section.get("separators"), ("\n\n", "\n", ". ", " ")),
    )

    return Settings(
        paths=paths,
        ingestion=ingestion,
        chunking=chunking,
        logging_level=str(logging_section.get("level", "INFO")).upper(),
        raw=payload,
    )


def get_settings() -> Settings:
    """Настройки проекта (кэшируются на процесс)."""
    return _cached_settings()


def _cached_settings() -> Settings:
    global _SETTINGS_CACHE
    if _SETTINGS_CACHE is None:
        _SETTINGS_CACHE = load_settings().ensure_dirs()
    return _SETTINGS_CACHE


def reset_settings_cache() -> None:
    """Сбросить кэш (полезно в тестах и при перечитывании конфига)."""
    global _SETTINGS_CACHE
    _SETTINGS_CACHE = None


_SETTINGS_CACHE: Settings | None = None
