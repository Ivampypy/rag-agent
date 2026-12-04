"""Вспомогательные модули: пути, работа с текстом."""

from __future__ import annotations

from .paths import (
    ProjectRootNotFound,
    ensure_dir,
    find_project_root,
    is_within,
    relative_to_root,
    resolve_path,
)

__all__ = [
    "ProjectRootNotFound",
    "ensure_dir",
    "find_project_root",
    "is_within",
    "relative_to_root",
    "resolve_path",
]
