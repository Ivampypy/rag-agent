"""Определение формата и размеров изображения без внешних библиотек.

Pillow тянет за собой бинарные колёса, а нам на этом шаге нужны только
формат, ширина и высота. Читаем заголовки PNG, JPEG и WebP вручную.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"

# Маркеры JPEG, в которых лежат размеры кадра (SOF0..SOF15, кроме DHT/JPG/DAC).
_SOF_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


@dataclass(frozen=True, slots=True)
class ImageInfo:
    """Что удалось узнать об изображении по заголовку."""

    format: str
    width: int | None = None
    height: int | None = None

    @property
    def size(self) -> tuple[int | None, int | None]:
        return self.width, self.height

    @property
    def has_dimensions(self) -> bool:
        return bool(self.width and self.height)


class ImageProbeError(ValueError):
    """Файл не похож на поддерживаемое изображение."""


def _probe_png(data: bytes) -> ImageInfo:
    if len(data) < 24 or data[:8] != PNG_SIGNATURE or data[12:16] != b"IHDR":
        raise ImageProbeError("повреждённый PNG")
    width, height = struct.unpack(">II", data[16:24])
    return ImageInfo("png", width, height)


def _probe_jpeg(data: bytes) -> ImageInfo:
    if not data.startswith(JPEG_SIGNATURE):
        raise ImageProbeError("повреждённый JPEG")

    position = 2
    length = len(data)
    while position + 9 < length:
        if data[position] != 0xFF:
            position += 1
            continue

        marker = data[position + 1]
        # Заполняющие байты 0xFF перед маркером
        if marker == 0xFF:
            position += 1
            continue
        # Маркеры без полезной нагрузки
        if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
            position += 2
            continue

        segment_length = struct.unpack(">H", data[position + 2 : position + 4])[0]
        if marker in _SOF_MARKERS:
            height, width = struct.unpack(">HH", data[position + 5 : position + 9])
            return ImageInfo("jpeg", width, height)
        position += 2 + segment_length

    # Размеры не нашли — формат верный, но битый файл.
    return ImageInfo("jpeg", None, None)


def _probe_webp(data: bytes) -> ImageInfo:
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ImageProbeError("повреждённый WebP")

    chunk = data[12:16]
    if chunk == b"VP8 ":
        width, height = struct.unpack("<HH", data[26:30])
        return ImageInfo("webp", width & 0x3FFF, height & 0x3FFF)
    if chunk == b"VP8L":
        bits = struct.unpack("<I", data[21:25])[0]
        return ImageInfo("webp", (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
    if chunk == b"VP8X":
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
        return ImageInfo("webp", width, height)

    return ImageInfo("webp", None, None)


def probe(path: Path | str) -> ImageInfo:
    """Определить формат и размеры по заголовку файла.

    :raises ImageProbeError: файл не PNG/JPEG/WebP или повреждён.
    """
    target = Path(path)
    data = target.read_bytes()
    if not data:
        raise ImageProbeError(f"{target.name}: пустой файл")

    if data.startswith(PNG_SIGNATURE):
        return _probe_png(data)
    if data.startswith(JPEG_SIGNATURE):
        return _probe_jpeg(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return _probe_webp(data)

    raise ImageProbeError(f"{target.name}: не PNG, не JPEG и не WebP")


__all__ = ["ImageInfo", "ImageProbeError", "probe"]
