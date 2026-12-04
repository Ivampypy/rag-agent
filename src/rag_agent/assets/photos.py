"""Фотографии пользователя: источник для «оживления» персонажа.

В отличие от аватара (готовая картинка персонажа), фотография — это
**пользовательский снимок**: человек, собака, кто угодно. Из неё позже
будет строиться анимация, поэтому хранилище держит не только исходник,
но и зарезервированные каталоги под производные данные.

Раскладка на диске::

    data/assets/photos/<photo_id>/
        original.png     # нетронутый исходник, никогда не перезаписывается
        photo.json       # метаданные + блок animation (заполнится позже)
        previews/        # производные картинки: кроп, квадрат, прозрачный фон
        frames/          # кадры анимации (зарезервировано)
        cache/           # кэш рендера, можно удалять

Смысл разделения: оригинал остаётся неприкосновенным, а всё, что из него
получено, можно пересобрать. Движок анимации может появиться любой —
он просто пишет в ``frames/`` и обновляет ``photo.json``.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .imageinfo import ImageProbeError, ImageInfo, probe

_ALLOWED_KINDS = {"person", "dog", "cat", "robot", "other"}
_SCHEMA_VERSION = 1

# Каталоги внутри карточки фотографии.
DIR_PREVIEWS = "previews"
DIR_FRAMES = "frames"
DIR_CACHE = "cache"


class PhotoError(RuntimeError):
    """Фотографию не удалось принять или прочитать."""


class PhotoNotFoundError(PhotoError):
    """Фотографии с таким идентификатором нет."""


def _slugify(value: str) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return text or "photo"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True, slots=True)
class Photo:
    """Карточка фотографии пользователя."""

    photo_id: str
    kind: str
    original: Path
    directory: Path
    metadata: dict[str, Any]
    width: int | None = None
    height: int | None = None

    @property
    def format(self) -> str:
        return str(self.metadata.get("format", ""))

    @property
    def frames_dir(self) -> Path:
        return self.directory / DIR_FRAMES

    @property
    def previews_dir(self) -> Path:
        return self.directory / DIR_PREVIEWS

    @property
    def animation(self) -> dict[str, Any]:
        """Блок метаданных, который заполнит движок анимации."""
        return dict(self.metadata.get("animation") or {})

    @property
    def is_animated(self) -> bool:
        return self.animation.get("status") == "ready"

    def frame_files(self) -> list[Path]:
        """Кадры анимации, если они уже есть."""
        if not self.frames_dir.exists():
            return []
        return sorted(
            path
            for path in self.frames_dir.iterdir()
            if path.is_file() and path.suffix.lower() in {".png", ".webp", ".jpg", ".jpeg"}
        )


class PhotoStore:
    """Каталог фотографий пользователя."""

    def __init__(
        self,
        root: Path | str,
        *,
        max_bytes: int = 25 * 1024 * 1024,
        formats: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".webp"),
    ) -> None:
        self.root = Path(root)
        self.max_bytes = max_bytes
        self.formats = tuple(item.lower() for item in formats)

    # ------------------------------------------------------------------ чтение
    def list(self) -> list[Photo]:
        if not self.root.exists():
            return []
        photos: list[Photo] = []
        for directory in sorted(self.root.iterdir()):
            if not directory.is_dir():
                continue
            try:
                photos.append(self._load(directory))
            except PhotoError:
                continue
        return photos

    def get(self, photo_id: str) -> Photo:
        directory = self.root / photo_id
        if not directory.is_dir():
            raise PhotoNotFoundError(f"Фотография '{photo_id}' не найдена в {self.root}")
        return self._load(directory)

    def exists(self, photo_id: str) -> bool:
        try:
            self.get(photo_id)
        except PhotoError:
            return False
        return True

    # ------------------------------------------------------------------ запись
    def import_photo(
        self,
        source: Path | str,
        *,
        name: str | None = None,
        kind: str = "person",
        overwrite: bool = False,
    ) -> Photo:
        """Скопировать снимок пользователя в хранилище.

        Исходник кладётся как ``original.<ext>`` и больше не меняется.
        """
        path = Path(source)
        if not path.is_file():
            raise PhotoError(f"Файл не найден: {path}")

        size = path.stat().st_size
        if size == 0:
            raise PhotoError(f"{path.name}: пустой файл")
        if size > self.max_bytes:
            raise PhotoError(
                f"{path.name}: {size / 1024 / 1024:.1f} МБ больше лимита "
                f"{self.max_bytes / 1024 / 1024:.0f} МБ"
            )

        suffix = path.suffix.lower()
        if suffix not in self.formats:
            raise PhotoError(
                f"{path.name}: формат {suffix or '<нет>'} не поддержан. "
                f"Разрешены: {', '.join(self.formats)}"
            )

        try:
            info: ImageInfo = probe(path)
        except ImageProbeError as exc:
            raise PhotoError(str(exc)) from exc

        if not _suffix_matches(suffix, info.format):
            raise PhotoError(
                f"{path.name}: расширение {suffix}, а внутри {info.format.upper()}"
            )

        if kind not in _ALLOWED_KINDS:
            raise PhotoError(
                f"Неизвестный тип '{kind}'. Доступно: {', '.join(sorted(_ALLOWED_KINDS))}"
            )

        photo_id = _slugify(name or path.stem)
        directory = self.root / photo_id
        if directory.exists() and not overwrite:
            raise PhotoError(
                f"Фотография '{photo_id}' уже есть. Используй overwrite=True или другое имя"
            )

        directory.mkdir(parents=True, exist_ok=True)
        for old in directory.glob("original.*"):
            old.unlink(missing_ok=True)

        target = directory / f"original{_canonical_suffix(info.format)}"
        data = path.read_bytes()
        target.write_bytes(data)

        # Каталоги под будущие производные создаём сразу: движку анимации
        # не придётся проверять их существование.
        for sub in (DIR_PREVIEWS, DIR_FRAMES, DIR_CACHE):
            (directory / sub).mkdir(exist_ok=True)

        metadata: dict[str, Any] = {
            "schema_version": _SCHEMA_VERSION,
            "photo_id": photo_id,
            "kind": kind,
            "format": info.format,
            "width": info.width,
            "height": info.height,
            "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "original_name": path.name,
            "added_at": _utc_now(),
            "animation": {
                "status": "pending",
                "engine": None,
                "frame_count": 0,
                "fps": None,
                "updated_at": None,
            },
        }
        self._write_metadata(directory, metadata)
        return Photo(
            photo_id=photo_id,
            kind=kind,
            original=target,
            directory=directory,
            metadata=metadata,
            width=info.width,
            height=info.height,
        )

    def remove(self, photo_id: str) -> None:
        photo = self.get(photo_id)
        for item in sorted(photo.directory.rglob("*"), key=lambda p: -len(p.parts)):
            if item.is_file():
                item.unlink(missing_ok=True)
            elif item.is_dir():
                item.rmdir()
        photo.directory.rmdir()

    # -------------------------------------------------- интеграция с анимацией
    def frames_dir(self, photo_id: str) -> Path:
        """Куда движок анимации складывает кадры."""
        photo = self.get(photo_id)
        photo.frames_dir.mkdir(exist_ok=True)
        return photo.frames_dir

    def previews_dir(self, photo_id: str) -> Path:
        photo = self.get(photo_id)
        photo.previews_dir.mkdir(exist_ok=True)
        return photo.previews_dir

    def cache_dir(self, photo_id: str) -> Path:
        photo = self.get(photo_id)
        (photo.directory / DIR_CACHE).mkdir(exist_ok=True)
        return photo.directory / DIR_CACHE

    def set_animation(
        self,
        photo_id: str,
        *,
        status: str,
        engine: str | None = None,
        frame_count: int | None = None,
        fps: float | None = None,
        extra: dict[str, Any] | None = None,
    ) -> Photo:
        """Записать состояние анимации (вызывает движок после генерации кадров)."""
        if status not in {"pending", "ready", "failed"}:
            raise PhotoError(f"Неизвестный статус анимации: {status}")

        photo = self.get(photo_id)
        metadata = dict(photo.metadata)
        animation = dict(metadata.get("animation") or {})
        animation.update(
            {
                "status": status,
                "engine": engine,
                "frame_count": frame_count if frame_count is not None else animation.get("frame_count", 0),
                "fps": fps if fps is not None else animation.get("fps"),
                "updated_at": _utc_now(),
            }
        )
        if extra:
            animation["params"] = dict(extra)
        metadata["animation"] = animation
        self._write_metadata(photo.directory, metadata)
        return Photo(
            photo_id=photo.photo_id,
            kind=photo.kind,
            original=photo.original,
            directory=photo.directory,
            metadata=metadata,
            width=photo.width,
            height=photo.height,
        )

    # ---------------------------------------------------------------- внутренности
    def _write_metadata(self, directory: Path, metadata: dict[str, Any]) -> None:
        (directory / "photo.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _load(self, directory: Path) -> Photo:
        meta_path = directory / "photo.json"
        if not meta_path.is_file():
            raise PhotoError(f"{directory.name}: нет photo.json")

        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise PhotoError(f"{directory.name}: битый photo.json ({exc.msg})") from exc

        originals = sorted(directory.glob("original.*"))
        if not originals:
            raise PhotoError(f"{directory.name}: нет файла original.*")
        if len(originals) > 1:
            raise PhotoError(f"{directory.name}: несколько файлов original.* — оставь один")

        return Photo(
            photo_id=str(metadata.get("photo_id", directory.name)),
            kind=str(metadata.get("kind", "other")),
            original=originals[0],
            directory=directory,
            metadata=metadata,
            width=metadata.get("width"),
            height=metadata.get("height"),
        )


def _suffix_matches(suffix: str, image_format: str) -> bool:
    if image_format == "jpeg":
        return suffix in {".jpg", ".jpeg"}
    return suffix == f".{image_format}"


def _canonical_suffix(image_format: str) -> str:
    return ".jpg" if image_format == "jpeg" else f".{image_format}"


__all__ = [
    "DIR_CACHE",
    "DIR_FRAMES",
    "DIR_PREVIEWS",
    "Photo",
    "PhotoError",
    "PhotoNotFoundError",
    "PhotoStore",
]
