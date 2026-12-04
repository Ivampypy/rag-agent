"""Анимации движения персонажа: видео или последовательность кадров.

Пользователь кладёт исходник в ``_inbox`` (или в любое место на диске),
а CLI переносит его в карточку набора::

    data/assets/motion/<clip_id>/
        source.mp4        # видео как есть, если загружали видео
        frames/           # кадры, если загружали папку или нарезали видео
        motion.json       # метаданные: fps, размеры, состояния, источник

Наборы привязываются к состояниям персонажа (``idle``, ``walk``, ``talk``,
``think``, ``sleep``): когда движок движения попросит кадр для состояния,
отрисовщик возьмёт нужный набор.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .imageinfo import ImageProbeError, probe

_SCHEMA_VERSION = 1
DIR_FRAMES = "frames"
INBOX = "_inbox"

KNOWN_STATES = ("idle", "walk", "talk", "think", "sleep", "wake", "paw")
FRAME_SUFFIXES = (".png", ".webp", ".jpg", ".jpeg")
VIDEO_SUFFIXES = (".mp4", ".webm", ".mov", ".gif", ".avi", ".mkv")


class MotionError(RuntimeError):
    """Набор анимации не удалось принять или прочитать."""


class MotionNotFoundError(MotionError):
    """Набора с таким идентификатором нет."""


def _slugify(value: str) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return text or "clip"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _video_kind(data: bytes) -> str | None:
    """Определить контейнер по первым байтам."""
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return "mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    if data[:6] in {b"GIF87a", b"GIF89a"}:
        return "gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"AVI ":
        return "avi"
    return None


@dataclass(frozen=True, slots=True)
class MotionClip:
    """Набор анимации движения."""

    clip_id: str
    kind: str
    directory: Path
    metadata: dict[str, Any]
    source: Path | None = None
    frames: tuple[Path, ...] = ()

    @property
    def fps(self) -> float | None:
        value = self.metadata.get("fps")
        return float(value) if value is not None else None

    @property
    def frame_count(self) -> int:
        return int(self.metadata.get("frame_count") or len(self.frames))

    @property
    def width(self) -> int | None:
        return self.metadata.get("width")

    @property
    def height(self) -> int | None:
        return self.metadata.get("height")

    @property
    def states(self) -> tuple[str, ...]:
        return tuple(self.metadata.get("states") or ())

    @property
    def loop(self) -> bool:
        return bool(self.metadata.get("loop", True))


class MotionStore:
    """Каталог наборов анимации."""

    def __init__(
        self,
        root: Path | str,
        *,
        max_bytes: int = 500 * 1024 * 1024,
        video_formats: tuple[str, ...] = VIDEO_SUFFIXES,
        frame_formats: tuple[str, ...] = FRAME_SUFFIXES,
    ) -> None:
        self.root = Path(root)
        self.max_bytes = max_bytes
        self.video_formats = tuple(item.lower() for item in video_formats)
        self.frame_formats = tuple(item.lower() for item in frame_formats)

    # ------------------------------------------------------------------ inbox
    def inbox(self) -> Path:
        """Каталог «сюда кладут файлы» — создаётся при обращении."""
        path = self.root / INBOX
        path.mkdir(parents=True, exist_ok=True)
        return path

    def inbox_files(self) -> list[Path]:
        """Что сейчас лежит в inbox (для `--import-inbox`)."""
        path = self.inbox()
        return sorted(
            item
            for item in path.iterdir()
            if (item.is_file() and item.suffix.lower() in self.video_formats)
            or (item.is_dir() and any(item.glob("*")))
        )

    # ------------------------------------------------------------------ чтение
    def list(self) -> list[MotionClip]:
        if not self.root.exists():
            return []
        clips: list[MotionClip] = []
        for directory in sorted(self.root.iterdir()):
            if not directory.is_dir() or directory.name == INBOX:
                continue
            try:
                clips.append(self._load(directory))
            except MotionError:
                continue
        return clips

    def get(self, clip_id: str) -> MotionClip:
        directory = self.root / clip_id
        if not directory.is_dir():
            raise MotionNotFoundError(f"Набор '{clip_id}' не найден в {self.root}")
        return self._load(directory)

    def exists(self, clip_id: str) -> bool:
        try:
            self.get(clip_id)
        except MotionError:
            return False
        return True

    # ------------------------------------------------------------------ запись
    def import_video(
        self,
        source: Path | str,
        *,
        name: str | None = None,
        states: Iterable[str] = ("walk",),
        loop: bool = True,
        overwrite: bool = False,
        extract_frames: bool = True,
    ) -> MotionClip:
        """Принять видеофайл как набор анимации.

        Для GIF по умолчанию кадры раскладываются в PNG: отрисовщику не нужен
        декодер, а fps и размеры попадают в метаданные.
        """
        path = Path(source)
        if not path.is_file():
            raise MotionError(f"Файл не найден: {path}")

        size = path.stat().st_size
        if size == 0:
            raise MotionError(f"{path.name}: пустой файл")
        if size > self.max_bytes:
            raise MotionError(
                f"{path.name}: {size / 1024 / 1024:.1f} МБ больше лимита "
                f"{self.max_bytes / 1024 / 1024:.0f} МБ"
            )

        suffix = path.suffix.lower()
        if suffix not in self.video_formats:
            raise MotionError(
                f"{path.name}: формат {suffix or '<нет>'} не поддержан. "
                f"Разрешены: {', '.join(self.video_formats)}"
            )

        data = path.read_bytes()
        container = _video_kind(data[:64])
        if container is None:
            raise MotionError(
                f"{path.name}: это не видео (ожидались mp4/webm/gif/avi/mov)"
            )

        clip_id = _slugify(name or path.stem)
        directory = self._prepare(clip_id, overwrite)
        target = directory / f"source{suffix}"
        target.write_bytes(data)

        frames_written, gif_details = 0, {}
        if container == "gif" and extract_frames:
            frames_written, gif_details = self._extract_gif_frames(target, directory)

        metadata: dict[str, Any] = {
            "schema_version": _SCHEMA_VERSION,
            "clip_id": clip_id,
            "kind": "video",
            "container": container,
            "source_name": path.name,
            "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "states": _normalize_states(states),
            "loop": bool(loop),
            "fps": gif_details.get("fps"),
            "frame_count": frames_written or 0,
            "width": gif_details.get("width"),
            "height": gif_details.get("height"),
            "added_at": _utc_now(),
            "frames_extracted": bool(frames_written),
        }
        if gif_details:
            metadata["gif"] = gif_details
        self._write(directory, metadata)
        return MotionClip(
            clip_id=clip_id,
            kind="video",
            directory=directory,
            metadata=metadata,
            source=target,
            frames=tuple(
                sorted(
                    item
                    for item in (directory / DIR_FRAMES).iterdir()
                    if item.is_file() and item.suffix.lower() == ".png"
                )
            )
            if (directory / DIR_FRAMES).is_dir()
            else (),
        )

    def _extract_gif_frames(
        self,
        gif_path: Path,
        directory: Path,
    ) -> tuple[int, dict[str, Any]]:
        """Разложить GIF в PNG-кадры, чтобы отрисовщику не нужен был декодер."""
        from .gif import GifError, decode_gif
        from .png import write_png

        try:
            info, frames = decode_gif(gif_path)
        except GifError as exc:
            raise MotionError(f"{gif_path.name}: не удалось разобрать GIF ({exc})") from exc

        frames_dir = directory / DIR_FRAMES
        frames_dir.mkdir(exist_ok=True)
        for index, frame in enumerate(frames):
            write_png(
                frames_dir / f"frame_{index:04d}.png",
                frame.width,
                frame.height,
                frame.rgba,
            )

        fps = info.average_fps
        details: dict[str, Any] = {
            "frame_count": info.frame_count,
            "loop_count": info.loop_count,
            "delays_ms": list(info.delays_ms),
            "fps": round(fps, 3) if fps else None,
            "width": info.width,
            "height": info.height,
        }
        return len(frames), details

    def import_frames(
        self,
        frames_source: Path | str,
        *,
        name: str | None = None,
        fps: float = 24.0,
        loop: bool = True,
        states: Iterable[str] = ("walk",),
        overwrite: bool = False,
    ) -> MotionClip:
        """Принять папку с кадрами (`frame_000.png`, `frame_001.png`, ...)."""
        source = Path(frames_source)
        if not source.is_dir():
            raise MotionError(f"Нет каталога с кадрами: {source}")

        candidates = sorted(
            item
            for item in source.iterdir()
            if item.is_file() and item.suffix.lower() in self.frame_formats
        )
        if not candidates:
            raise MotionError(f"{source}: нет картинок ({', '.join(self.frame_formats)})")

        width = height = None
        for frame in candidates:
            try:
                info = probe(frame)
            except ImageProbeError as exc:
                raise MotionError(f"{frame.name}: {exc}") from exc
            if width is None:
                width, height = info.width, info.height
            elif (info.width, info.height) != (width, height):
                raise MotionError(
                    f"{frame.name}: размер {info.width}x{info.height}, "
                    f"а первый кадр {width}x{height} — кадры должны совпадать"
                )

        clip_id = _slugify(name or source.name)
        directory = self._prepare(clip_id, overwrite)
        frames_dir = directory / DIR_FRAMES
        frames_dir.mkdir(exist_ok=True)

        for index, frame in enumerate(candidates):
            target = frames_dir / f"frame_{index:04d}{frame.suffix.lower()}"
            target.write_bytes(frame.read_bytes())

        digest = hashlib.sha256()
        for frame in candidates:
            digest.update(frame.read_bytes())

        metadata: dict[str, Any] = {
            "schema_version": _SCHEMA_VERSION,
            "clip_id": clip_id,
            "kind": "frames",
            "source_name": source.name,
            "frame_count": len(candidates),
            "fps": float(fps),
            "loop": bool(loop),
            "width": width,
            "height": height,
            "states": _normalize_states(states),
            "sha256": digest.hexdigest(),
            "added_at": _utc_now(),
        }
        self._write(directory, metadata)
        return self.get(clip_id)

    def remove(self, clip_id: str) -> None:
        clip = self.get(clip_id)
        for item in sorted(clip.directory.rglob("*"), key=lambda p: -len(p.parts)):
            if item.is_file():
                item.unlink(missing_ok=True)
            elif item.is_dir():
                item.rmdir()
        clip.directory.rmdir()

    # ---------------------------------------------------------------- внутренности
    def _prepare(self, clip_id: str, overwrite: bool) -> Path:
        directory = self.root / clip_id
        if directory.exists():
            if not overwrite:
                raise MotionError(
                    f"Набор '{clip_id}' уже есть. Используй overwrite=True или другое имя"
                )
            for item in sorted(directory.rglob("*"), key=lambda p: -len(p.parts)):
                if item.is_file():
                    item.unlink(missing_ok=True)
                elif item.is_dir():
                    item.rmdir()
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def _write(self, directory: Path, metadata: dict[str, Any]) -> None:
        (directory / "motion.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _load(self, directory: Path) -> MotionClip:
        meta_path = directory / "motion.json"
        if not meta_path.is_file():
            raise MotionError(f"{directory.name}: нет motion.json")

        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise MotionError(f"{directory.name}: битый motion.json ({exc.msg})") from exc

        sources = sorted(directory.glob("source.*"))
        frames_dir = directory / DIR_FRAMES
        frames: tuple[Path, ...] = ()
        if frames_dir.is_dir():
            frames = tuple(
                sorted(
                    item
                    for item in frames_dir.iterdir()
                    if item.is_file() and item.suffix.lower() in FRAME_SUFFIXES
                )
            )

        if not sources and not frames:
            raise MotionError(f"{directory.name}: ни видео, ни кадров")

        return MotionClip(
            clip_id=str(metadata.get("clip_id", directory.name)),
            kind=str(metadata.get("kind", "video" if sources else "frames")),
            directory=directory,
            metadata=metadata,
            source=sources[0] if sources else None,
            frames=frames,
        )


def _normalize_states(states: Iterable[str]) -> list[str]:
    result: list[str] = []
    for state in states:
        value = str(state).strip().lower()
        if value not in KNOWN_STATES:
            raise MotionError(
                f"Неизвестное состояние '{state}'. Доступно: {', '.join(KNOWN_STATES)}"
            )
        if value not in result:
            result.append(value)
    return result or ["walk"]


__all__ = [
    "FRAME_SUFFIXES",
    "INBOX",
    "KNOWN_STATES",
    "MotionClip",
    "MotionError",
    "MotionNotFoundError",
    "MotionStore",
    "VIDEO_SUFFIXES",
]
