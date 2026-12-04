"""Разбор и декодирование GIF без внешних библиотек.

Pillow и ffmpeg на машине могут отсутствовать, а GIF — самый вероятный формат
для анимации персонажа. Поэтому здесь свой минимальный декодер:

* :func:`read_gif_info` — размеры, число кадров, задержки, зацикленность;
* :func:`decode_gif` — кадры в RGBA с учётом прозрачности и disposal-методов.

Декодер не претендует на скорость: он нужен разово при импорте набора,
чтобы разложить GIF в PNG-кадры.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


class GifError(ValueError):
    """Файл не является корректным GIF."""


@dataclass(frozen=True, slots=True)
class GifInfo:
    width: int
    height: int
    frame_count: int
    loop_count: int | None
    delays_ms: tuple[int, ...]

    @property
    def total_duration_ms(self) -> int:
        return sum(self.delays_ms)

    @property
    def average_fps(self) -> float | None:
        if not self.delays_ms:
            return None
        total = self.total_duration_ms
        if total <= 0:
            return None
        return len(self.delays_ms) * 1000.0 / total


@dataclass(frozen=True, slots=True)
class GifFrame:
    """Кадр в RGBA (по 4 байта на пиксель)."""

    width: int
    height: int
    rgba: bytes
    delay_ms: int


def _u16(data: bytes, offset: int) -> int:
    return data[offset] | (data[offset + 1] << 8)


def _skip_sub_blocks(data: bytes, offset: int) -> int:
    """Пропустить цепочку под-блоков, вернуть позицию после терминатора."""
    while offset < len(data):
        size = data[offset]
        offset += 1
        if size == 0:
            return offset
        offset += size
    raise GifError("неожиданный конец файла в под-блоках")


def _read_sub_blocks(data: bytes, offset: int) -> tuple[bytes, int]:
    chunks: list[bytes] = []
    while offset < len(data):
        size = data[offset]
        offset += 1
        if size == 0:
            return b"".join(chunks), offset
        chunks.append(data[offset : offset + size])
        offset += size
    raise GifError("неожиданный конец файла в данных изображения")


def _header(data: bytes) -> tuple[int, int, int]:
    if data[:6] not in {b"GIF87a", b"GIF89a"}:
        raise GifError("нет подписи GIF")
    width = _u16(data, 6)
    height = _u16(data, 8)
    packed = data[10]
    offset = 13
    if packed & 0x80:  # есть глобальная таблица цветов
        offset += 3 * (1 << ((packed & 0x07) + 1))
    return width, height, offset


def read_gif_info(path: Path | str) -> GifInfo:
    """Пройти по блокам GIF и собрать статистику без декодирования пикселей."""
    data = Path(path).read_bytes()
    width, height, offset = _header(data)

    delays: list[int] = []
    loop_count: int | None = None
    frames = 0
    pending_delay = 0

    while offset < len(data):
        marker = data[offset]

        if marker == 0x3B:  # трейлер
            break

        if marker == 0x21:  # расширение
            label = data[offset + 1]
            if label == 0xF9:  # Graphic Control Extension
                block_size = data[offset + 2]
                pending_delay = _u16(data, offset + 4) * 10
                offset += 2 + 1 + block_size
                offset = _skip_sub_blocks(data, offset)
            elif label == 0xFF:  # Application Extension (NETSCAPE2.0)
                block_size = data[offset + 2]
                application = data[offset + 3 : offset + 3 + block_size]
                offset += 2 + 1 + block_size
                sub_data, offset = _read_sub_blocks(data, offset)
                if application.startswith(b"NETSCAPE") and len(sub_data) >= 3 and sub_data[0] == 1:
                    loop_count = sub_data[1] | (sub_data[2] << 8)
            else:
                offset += 2
                offset = _skip_sub_blocks(data, offset)
            continue

        if marker == 0x2C:  # Image Descriptor
            packed = data[offset + 9]
            offset += 10
            if packed & 0x80:  # локальная таблица цветов
                offset += 3 * (1 << ((packed & 0x07) + 1))
            offset += 1  # минимальный размер кода LZW
            _, offset = _read_sub_blocks(data, offset)
            frames += 1
            delays.append(pending_delay)
            pending_delay = 0
            continue

        raise GifError(f"неизвестный блок 0x{marker:02X} на позиции {offset}")

    if frames == 0:
        raise GifError("в файле нет кадров")

    return GifInfo(
        width=width,
        height=height,
        frame_count=frames,
        loop_count=loop_count,
        delays_ms=tuple(delays),
    )


def _lzw_decode(data: bytes, min_code_size: int, pixel_count: int) -> bytearray:
    clear = 1 << min_code_size
    end = clear + 1

    # Быстрое чтение битов: берём 3 байта и сдвигаем.
    def read_code(position: int, size: int) -> int:
        index = position >> 3
        chunk = int.from_bytes(data[index : index + 3].ljust(3, b"\x00"), "little")
        return (chunk >> (position & 7)) & ((1 << size) - 1)

    table: list[bytes] = [bytes([value]) for value in range(clear)] + [b"", b""]
    code_size = min_code_size + 1
    position = 0
    total_bits = len(data) * 8
    previous: bytes | None = None
    output = bytearray()

    while position + code_size <= total_bits:
        code = read_code(position, code_size)
        position += code_size

        if code == clear:
            table = [bytes([value]) for value in range(clear)] + [b"", b""]
            code_size = min_code_size + 1
            previous = None
            continue
        if code == end:
            break

        if code < len(table) and table[code]:
            entry = table[code]
        elif code == len(table) and previous is not None:
            entry = previous + previous[:1]
        else:
            break  # битые данные — отдаём то, что успели

        output += entry
        if previous is not None and len(table) < 4096:
            table.append(previous + entry[:1])
            if len(table) == (1 << code_size) and code_size < 12:
                code_size += 1
        previous = entry

        if len(output) >= pixel_count:
            break

    return output[:pixel_count]


def _apply_interlace(rows: list[bytes]) -> list[bytes]:
    """Разложить строки в порядке чересстрочной развёртки."""
    order: list[int] = []
    for start, step in ((0, 8), (4, 8), (2, 4), (1, 2)):
        order.extend(range(start, len(rows), step))
    return [rows[index] for index in order if index < len(rows)]


def decode_gif(path: Path | str) -> tuple[GifInfo, list[GifFrame]]:
    """Декодировать все кадры в RGBA с учётом disposal и прозрачности."""
    data = Path(path).read_bytes()
    screen_width, screen_height, offset = _header(data)

    global_palette: list[tuple[int, int, int]] = []
    if data[10] & 0x80:
        count = 1 << ((data[10] & 0x07) + 1)
        base = 13
        global_palette = [
            (data[base + i * 3], data[base + i * 3 + 1], data[base + i * 3 + 2])
            for i in range(count)
        ]

    canvas = bytearray(screen_width * screen_height * 4)
    frames: list[GifFrame] = []
    delays: list[int] = []
    loop_count: int | None = None

    transparent_index: int | None = None
    disposal = 0
    pending_delay = 0

    while offset < len(data):
        marker = data[offset]
        if marker == 0x3B:
            break

        if marker == 0x21:
            label = data[offset + 1]
            if label == 0xF9:
                block_size = data[offset + 2]
                packed = data[offset + 3]
                disposal = (packed >> 2) & 0x07
                pending_delay = _u16(data, offset + 4) * 10
                transparent_index = data[offset + 6] if packed & 0x01 else None
                offset += 2 + 1 + block_size
                offset = _skip_sub_blocks(data, offset)
            elif label == 0xFF:
                block_size = data[offset + 2]
                application = data[offset + 3 : offset + 3 + block_size]
                offset += 2 + 1 + block_size
                sub_data, offset = _read_sub_blocks(data, offset)
                if application.startswith(b"NETSCAPE") and len(sub_data) >= 3 and sub_data[0] == 1:
                    loop_count = sub_data[1] | (sub_data[2] << 8)
            else:
                offset += 2
                offset = _skip_sub_blocks(data, offset)
            continue

        if marker != 0x2C:
            raise GifError(f"неизвестный блок 0x{marker:02X} на позиции {offset}")

        left = _u16(data, offset + 1)
        top = _u16(data, offset + 3)
        frame_width = _u16(data, offset + 5)
        frame_height = _u16(data, offset + 7)
        packed = data[offset + 9]
        interlaced = bool(packed & 0x40)
        offset += 10

        palette = global_palette
        if packed & 0x80:
            count = 1 << ((packed & 0x07) + 1)
            palette = [
                (data[offset + i * 3], data[offset + i * 3 + 1], data[offset + i * 3 + 2])
                for i in range(count)
            ]
            offset += 3 * count

        min_code_size = data[offset]
        offset += 1
        compressed, offset = _read_sub_blocks(data, offset)

        pixels = _lzw_decode(compressed, min_code_size, frame_width * frame_height)

        rows: list[bytes] = [
            bytes(pixels[row * frame_width : (row + 1) * frame_width])
            for row in range(frame_height)
        ]
        if interlaced:
            rows = _apply_interlace(rows)

        saved = bytes(canvas) if disposal == 3 else None

        for y, row in enumerate(rows):
            target_y = top + y
            if target_y >= screen_height:
                continue
            for x, index in enumerate(row):
                target_x = left + x
                if target_x >= screen_width:
                    continue
                if transparent_index is not None and index == transparent_index:
                    continue
                red, green, blue = (
                    palette[index] if index < len(palette) else (0, 0, 0)
                )
                position = (target_y * screen_width + target_x) * 4
                canvas[position] = red
                canvas[position + 1] = green
                canvas[position + 2] = blue
                canvas[position + 3] = 255

        frames.append(
            GifFrame(
                width=screen_width,
                height=screen_height,
                rgba=bytes(canvas),
                delay_ms=pending_delay,
            )
        )
        delays.append(pending_delay)

        # Подготовка холста к следующему кадру.
        if disposal == 2:
            for y in range(top, min(top + frame_height, screen_height)):
                start = (y * screen_width + left) * 4
                end = (y * screen_width + min(left + frame_width, screen_width)) * 4
                canvas[start:end] = b"\x00" * (end - start)
        elif disposal == 3 and saved is not None:
            canvas = bytearray(saved)

        pending_delay = 0
        transparent_index = None

    if not frames:
        raise GifError("в файле нет кадров")

    info = GifInfo(
        width=screen_width,
        height=screen_height,
        frame_count=len(frames),
        loop_count=loop_count,
        delays_ms=tuple(delays),
    )
    return info, frames


__all__ = ["GifError", "GifFrame", "GifInfo", "decode_gif", "read_gif_info"]
