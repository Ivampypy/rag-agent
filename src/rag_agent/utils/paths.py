"""Работа с путями проекта.

Модуль закрепляет корень репозитория и правила преобразования путей,
чтобы остальной код не собирал относительные пути руками и не зависел
от текущего каталога запуска (cwd).

Корень ищется вверх по дереву по маркерам `.git` и `config/settings.toml`.
"""

from __future__ import annotations

from pathlib import Path

_MARKERS: tuple[Path, ...] = (Path(".git"), Path("config") / "settings.toml")
_MAX_DEPTH = 12


class ProjectRootNotFound(RuntimeError):
    """Не удалось определить корень проекта."""


def find_project_root(start: Path | str | None = None) -> Path:
    """Найти корень проекта, поднимаясь вверх от ``start``.

    :param start: файл или каталог внутри проекта. По умолчанию — сам модуль.
    :raises ProjectRootNotFound: если ни один маркер не найден.
    """
    anchor = Path(start) if start is not None else Path(__file__)
    current = anchor.resolve()
    if current.is_file():
        current = current.parent

    for _ in range(_MAX_DEPTH):
        if any((current / marker).exists() for marker in _MARKERS):
            return current
        if current.parent == current:
            break
        current = current.parent

    markers = ", ".join(str(marker) for marker in _MARKERS)
    raise ProjectRootNotFound(f"Корень проекта не найден (маркеры: {markers}) от {anchor}")


def ensure_dir(path: Path | str) -> Path:
    """Создать каталог (вместе с родителями), если его ещё нет."""
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    return target


def resolve_path(root: Path, value: Path | str, *, must_exist: bool = False) -> Path:
    """Превратить путь из конфига в абсолютный.

    Относительный путь склеивается с ``root``, абсолютный — остаётся как есть.
    """
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = (Path(root) / candidate).resolve()
    if must_exist and not candidate.exists():
        raise FileNotFoundError(candidate)
    return candidate


def is_within(path: Path | str, parent: Path | str) -> bool:
    """Лежит ли ``path`` внутри ``parent`` (после разрешения симлинков)."""
    try:
        Path(path).resolve().relative_to(Path(parent).resolve())
    except ValueError:
        return False
    return True


def relative_to_root(path: Path | str, root: Path | str) -> str:
    """Путь относительно корня в posix-виде; если снаружи — абсолютный posix."""
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()
