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
    "assets": "data/assets",
    "photos": "data/assets/photos",
    "motion": "data/assets/motion",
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
    assets: Path
    avatars: Path
    photos: Path
    motion: Path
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
            "assets": self.assets,
            "avatars": self.avatars,
            "photos": self.photos,
            "motion": self.motion,
        }

    def ensure_dirs(self) -> None:
        """Создать все рабочие каталоги (включая родительские)."""
        for path in (
            self.raw,
            self.processed,
            self.index,
            self.chroma,
            self.models,
            self.logs,
            self.assets,
            self.avatars,
            self.photos,
            self.motion,
        ):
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
    """Параметры нарезки на чанки."""

    chunk_size: int = 800
    chunk_overlap: int = 150
    separators: tuple[str, ...] = ("\n\n", "\n", ". ", " ")

    def __post_init__(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("chunk_size должен быть больше нуля")
        if not 0 <= self.chunk_overlap < self.chunk_size:
            raise ValueError("chunk_overlap должен быть в диапазоне [0, chunk_size)")


@dataclass(frozen=True, slots=True)
class EmbeddingsSettings:
    """Параметры модели эмбеддингов."""

    provider: str = "ollama"
    model: str = "bge-m3"
    dimension: int = 1024
    base_url: str = "http://127.0.0.1:11434"
    batch_size: int = 32

    def __post_init__(self) -> None:
        if self.dimension <= 0:
            raise ValueError("dimension должен быть больше нуля")


@dataclass(frozen=True, slots=True)
class VectorStoreSettings:
    """Параметры векторного хранилища."""

    provider: str = "chroma"
    collection: str = "rag_documents"
    distance: str = "cosine"


@dataclass(frozen=True, slots=True)
class LLMSettings:
    """Параметры локальной языковой модели.

    По умолчанию — модель с разрешительной лицензией (Apache 2.0), чтобы
    проект можно было использовать и распространять коммерчески.
    GigaChat 4 подключается отдельными профилями в ``config/``.
    """

    provider: str = "ollama"
    model: str = "qwen2.5:7b"
    base_url: str = "http://127.0.0.1:11434"
    api_key: str = "local"
    temperature: float = 0.2
    num_ctx: int = 8192
    max_tokens: int = 1024
    timeout_seconds: int = 180
    # GigaChat 4: False — instant, True — reasoning. None — не передавать.
    reasoning: bool | None = False


@dataclass(frozen=True, slots=True)
class AgentSettings:
    """Поведение персонажа: движение, анимации, аватар по умолчанию."""

    display_name: str = "Raggy"
    motion_fps: int = 30
    walk_speed_px_per_second: float = 120.0
    idle_animation: str = "breathe"
    default_avatar: str = "default"


@dataclass(frozen=True, slots=True)
class AssetsSettings:
    """Пользовательские изображения (человек, собака, любой персонаж)."""

    max_avatar_mb: int = 20
    formats: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".webp")

    @property
    def max_avatar_bytes(self) -> int:
        return self.max_avatar_mb * 1024 * 1024


@dataclass(frozen=True, slots=True)
class PhotoSettings:
    """Пользовательские фотографии, которые потом «оживляются»."""

    max_photo_mb: int = 25
    formats: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".webp")
    # Максимальная сторона производных превью (кроп, квадрат, фон)
    preview_max_side: int = 1024

    @property
    def max_photo_bytes(self) -> int:
        return self.max_photo_mb * 1024 * 1024


@dataclass(frozen=True, slots=True)
class MotionSettings:
    """Наборы анимации движения персонажа."""

    max_motion_mb: int = 500
    video_formats: tuple[str, ...] = (".mp4", ".webm", ".mov", ".gif", ".avi", ".mkv")
    frame_formats: tuple[str, ...] = (".png", ".webp", ".jpg", ".jpeg")
    default_fps: float = 24.0

    @property
    def max_motion_bytes(self) -> int:
        return self.max_motion_mb * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Settings:
    """Полный набор настроек приложения."""

    paths: Paths
    ingestion: IngestionSettings = field(default_factory=IngestionSettings)
    chunking: ChunkingSettings = field(default_factory=ChunkingSettings)
    embeddings: EmbeddingsSettings = field(default_factory=EmbeddingsSettings)
    vectorstore: VectorStoreSettings = field(default_factory=VectorStoreSettings)
    llm: LLMSettings = field(default_factory=LLMSettings)
    agent: AgentSettings = field(default_factory=AgentSettings)
    assets: AssetsSettings = field(default_factory=AssetsSettings)
    photos: PhotoSettings = field(default_factory=PhotoSettings)
    motion: MotionSettings = field(default_factory=MotionSettings)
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
    embeddings_section = payload.get("embeddings", {}) or {}
    vectorstore_section = payload.get("vectorstore", {}) or {}
    llm_section = payload.get("llm", {}) or {}
    agent_section = payload.get("agent", {}) or {}
    assets_section = payload.get("assets", {}) or {}
    photos_section = payload.get("photos", {}) or {}
    motion_section = payload.get("motion", {}) or {}
    logging_section = payload.get("logging", {}) or {}

    resolved = {
        name: resolve_path(project_root, paths_section.get(name, default))
        for name, default in _DEFAULT_PATHS.items()
    }
    parsed_output = resolve_path(
        project_root,
        ingestion_section.get("output", "data/processed/documents.jsonl"),
    )
    assets_dir = resolve_path(project_root, assets_section.get("avatars", "data/assets/avatars"))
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
        assets=resolved["assets"],
        avatars=assets_dir,
        photos=resolved["photos"],
        motion=resolved["motion"],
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

    embeddings = EmbeddingsSettings(
        provider=str(embeddings_section.get("provider", "ollama")).lower(),
        model=str(embeddings_section.get("model", "bge-m3")),
        dimension=int(embeddings_section.get("dimension", 1024)),
        base_url=str(embeddings_section.get("base_url", "http://127.0.0.1:11434")),
        batch_size=int(embeddings_section.get("batch_size", 32)),
    )

    vectorstore = VectorStoreSettings(
        provider=str(vectorstore_section.get("provider", "chroma")).lower(),
        collection=str(vectorstore_section.get("collection", "rag_documents")),
        distance=str(vectorstore_section.get("distance", "cosine")).lower(),
    )

    llm = LLMSettings(
        provider=str(llm_section.get("provider", "ollama")).lower(),
        model=str(llm_section.get("model", "qwen2.5:7b")),
        base_url=str(llm_section.get("base_url", "http://127.0.0.1:11434")),
        api_key=str(llm_section.get("api_key", "local")),
        temperature=float(llm_section.get("temperature", 0.2)),
        num_ctx=int(llm_section.get("num_ctx", 8192)),
        max_tokens=int(llm_section.get("max_tokens", 1024)),
        timeout_seconds=int(llm_section.get("timeout_seconds", 180)),
        reasoning=llm_section.get("reasoning", False),
    )

    agent = AgentSettings(
        display_name=str(agent_section.get("display_name", "Raggy")),
        motion_fps=int(agent_section.get("motion_fps", 30)),
        walk_speed_px_per_second=float(agent_section.get("walk_speed_px_per_second", 120.0)),
        idle_animation=str(agent_section.get("idle_animation", "breathe")),
        default_avatar=str(agent_section.get("default_avatar", "default")),
    )

    assets = AssetsSettings(
        max_avatar_mb=int(assets_section.get("max_avatar_mb", 20)),
        formats=_as_tuple(assets_section.get("formats"), (".png", ".jpg", ".jpeg", ".webp")),
    )

    photos = PhotoSettings(
        max_photo_mb=int(photos_section.get("max_photo_mb", 25)),
        formats=_as_tuple(photos_section.get("formats"), (".png", ".jpg", ".jpeg", ".webp")),
        preview_max_side=int(photos_section.get("preview_max_side", 1024)),
    )

    motion = MotionSettings(
        max_motion_mb=int(motion_section.get("max_motion_mb", 500)),
        video_formats=_as_tuple(
            motion_section.get("video_formats"), (".mp4", ".webm", ".mov", ".gif", ".avi", ".mkv")
        ),
        frame_formats=_as_tuple(
            motion_section.get("frame_formats"), (".png", ".webp", ".jpg", ".jpeg")
        ),
        default_fps=float(motion_section.get("default_fps", 24.0)),
    )

    return Settings(
        paths=paths,
        ingestion=ingestion,
        chunking=chunking,
        embeddings=embeddings,
        vectorstore=vectorstore,
        llm=llm,
        agent=agent,
        assets=assets,
        photos=photos,
        motion=motion,
        logging_level=str(logging_section.get("level", "INFO")).upper(),
        raw=payload,
    )


def get_settings() -> Settings:
    """Настройки проекта (кэшируются на процесс)."""
    global _SETTINGS_CACHE
    if _SETTINGS_CACHE is None:
        _SETTINGS_CACHE = load_settings().ensure_dirs()
    return _SETTINGS_CACHE


def reset_settings_cache() -> None:
    """Сбросить кэш (полезно в тестах и при перечитывании конфига)."""
    global _SETTINGS_CACHE
    _SETTINGS_CACHE = None


_SETTINGS_CACHE: Settings | None = None
