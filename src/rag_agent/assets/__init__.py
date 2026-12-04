"""Пользовательские ресурсы: аватары персонажа."""

from __future__ import annotations

from .avatar import Avatar, AvatarError, AvatarNotFoundError, AvatarStore

__all__ = ["Avatar", "AvatarError", "AvatarNotFoundError", "AvatarStore"]
