"""Пользовательские ресурсы: аватары и фотографии для анимации."""

from __future__ import annotations

from .avatar import Avatar, AvatarError, AvatarNotFoundError, AvatarStore
from .imageinfo import ImageInfo, ImageProbeError, probe
from .motion import MotionClip, MotionError, MotionNotFoundError, MotionStore
from .photos import Photo, PhotoError, PhotoNotFoundError, PhotoStore

__all__ = [
    "Avatar",
    "AvatarError",
    "AvatarNotFoundError",
    "AvatarStore",
    "ImageInfo",
    "ImageProbeError",
    "MotionClip",
    "MotionError",
    "MotionNotFoundError",
    "MotionStore",
    "Photo",
    "PhotoError",
    "PhotoNotFoundError",
    "PhotoStore",
    "probe",
]
