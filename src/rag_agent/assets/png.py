"""Запись PNG без внешних библиотек (RGBA, 8 бит на канал).

Нужен, чтобы раскладывать кадры GIF в обычные картинки: отрисовщик
и тесты работают с PNG, а Pillow в зависимостях нет.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path


def _chunk(kind: bytes, payload: bytes) -> bytes:
    return (
        struct.pack(">I", len(payload))
        + kind
        + payload
        + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
    )


def encode_png(width: int, height: int, rgba: bytes) -> bytes:
    """Собрать PNG из сырых RGBA-пикселей."""
    expected = width * height * 4
    if len(rgba) != expected:
        raise ValueError(f"ожидалось {expected} байт RGBA, получено {len(rgba)}")

    raw = bytearray()
    stride = width * 4
    for row in range(height):
        raw.append(0)  # фильтр None
        start = row * stride
        raw += rgba[start : start + stride]

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + _chunk(b"IEND", b"")
    )


def write_png(path: Path | str, width: int, height: int, rgba: bytes) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(encode_png(width, height, rgba))
    return target


__all__ = ["encode_png", "write_png"]
