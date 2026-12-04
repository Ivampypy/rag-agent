"""Пользовательские аватары: «своя картинка» человека, собаки или кого угодно.

Файл просто копируется в ``data/assets/avatars/<имя>/source.<ext>`` рядом
с ``meta.json``. Никакой обработки (удаление фона, нарезка кадров) здесь нет:
это отдельный шаг с Pillow, когда картинка уже загружена.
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

_ALLOWED_KINDS = {"person", "dog", "cat", "robot", "other"}


class AvatarError(RuntimeError):
    """Картинку не удалось принять: формат, размер или имя."""


class AvatarNotFoundError(AvatarError):
    """Аватара с таким именем нет."""


@dataclass(frozen=True, slots=True)
class Avatar:
    name: str
    kind: str
    image: Path
    directory: Path
    metadata: dict[str, Any]

    @property
    def exists(self) -> bool:
        return self.image.is_file()


def _slugify(value: str) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return text or "avatar"


def _detect_format(path: Path, allowed: tuple[str, ...]) -> str:
    suffix = path.suffix.lower()
    if suffix not in allowed:
        raise AvatarError(
            f"{path.name}: формат {suffix or '<нет>'} не поддержан. Разрешены: {', '.join(allowed)}"
        )

    header = path.read_bytes()[:16]
    is_png = header.startswith(b"\x89PNG\r\n\x1a\n")
    is_jpeg = header.startswith(b"\xff\xd8\xff")
    is_webp = header[:4] == b"RIFF" and header[8:12] == b"WEBP"

    if suffix == ".png" and not is_png:
        raise AvatarError(f"{path.name}: расширение .png, но содержимое не PNG")
    if suffix in {".jpg", ".jpeg"} and not is_jpeg:
        raise AvatarError(f"{path.name}: расширение {suffix}, но содержимое не JPEG")
    if suffix == ".webp" and not is_webp:
        raise AvatarError(f"{path.name}: расширение .webp, но содержимое не WEBP")
    return suffix


class AvatarStore:
    """Каталог аватаров пользователя."""

    def __init__(
        self,
        root: Path | str,
        *,
        max_bytes: int = 20 * 1024 * 1024,
        formats: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".webp"),
    ) -> None:
        self.root = Path(root)
        self.max_bytes = max_bytes
        self.formats = tuple(item.lower() for item in formats)

    # ------------------------------------------------------------------ чтение
    def list(self) -> list[Avatar]:
        if not self.root.exists():
            return []
        avatars: list[Avatar] = []
        for directory in sorted(self.root.iterdir()):
            if not directory.is_dir():
                continue
            try:
                avatars.append(self._load(directory))
            except AvatarError:
                continue
        return avatars

    def get(self, name: str) -> Avatar:
        directory = self.root / name
        if not directory.is_dir():
            raise AvatarNotFoundError(f"Аватар '{name}' не найден в {self.root}")
        return self._load(directory)

    def exists(self, name: str) -> bool:
        try:
            self.get(name)
        except AvatarError:
            return False
        return True

    # ------------------------------------------------------------------ запись
    def import_image(
        self,
        source: Path | str,
        *,
        name: str | None = None,
        kind: str = "other",
        overwrite: bool = False,
    ) -> Avatar:
        """Скопировать картинку пользователя в хранилище аватаров."""
        path = Path(source)
        if not path.is_file():
            raise AvatarError(f"Файл не найден: {path}")

        size = path.stat().st_size
        if size == 0:
            raise AvatarError(f"{path.name}: пустой файл")
        if size > self.max_bytes:
            raise AvatarError(
                f"{path.name}: {size / 1024 / 1024:.1f} МБ больше лимита "
                f"{self.max_bytes / 1024 / 1024:.0f} МБ"
            )

        suffix = _detect_format(path, self.formats)

        if kind not in _ALLOWED_KINDS:
            raise AvatarError(
                f"Неизвестный тип '{kind}'. Доступно: {', '.join(sorted(_ALLOWED_KINDS))}"
            )

        slug = _slugify(name or path.stem)
        directory = self.root / slug
        if directory.exists() and not overwrite:
            raise AvatarError(f"Аватар '{slug}' уже есть. Используй overwrite=True или другое имя")

        directory.mkdir(parents=True, exist_ok=True)
        for old in directory.glob("source.*"):
            old.unlink(missing_ok=True)

        target = directory / f"source{suffix}"
        data = path.read_bytes()
        target.write_bytes(data)

        metadata: dict[str, Any] = {
            "name": slug,
            "kind": kind,
            "format": suffix.lstrip("."),
            "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "original_name": path.name,
            "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        (directory / "meta.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return Avatar(
            name=slug,
            kind=kind,
            image=target,
            directory=directory,
            metadata=metadata,
        )

    def remove(self, name: str) -> None:
        avatar = self.get(name)
        for file in avatar.directory.glob("*"):
            file.unlink(missing_ok=True)
        avatar.directory.rmdir()

    # ---------------------------------------------------------------- внутренности
    def _load(self, directory: Path) -> Avatar:
        meta_path = directory / "meta.json"
        if not meta_path.is_file():
            raise AvatarError(f"{directory.name}: нет meta.json")

        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise AvatarError(f"{directory.name}: битый meta.json ({exc.msg})") from exc

        images = sorted(directory.glob("source.*"))
        if not images:
            raise AvatarError(f"{directory.name}: нет файла source.*")
        if len(images) > 1:
            raise AvatarError(f"{directory.name}: несколько файлов source.* — оставь один")

        return Avatar(
            name=str(metadata.get("name", directory.name)),
            kind=str(metadata.get("kind", "other")),
            image=images[0],
            directory=directory,
            metadata=metadata,
        )


__all__ = ["Avatar", "AvatarError", "AvatarNotFoundError", "AvatarStore"]
