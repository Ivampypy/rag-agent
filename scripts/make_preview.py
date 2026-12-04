#!/usr/bin/env python
"""Собрать картинку-раскадровку: как пёс идёт и как поднимает лапу.

Берёт кадры прямо из GIF-наборов в data/assets/motion, раскладывает их
по холсту и сохраняет PNG. Никаких зависимостей: декодер GIF и писатель PNG
свои, в rag_agent.assets.

    python scripts/make_preview.py
    python scripts/make_preview.py --out docs/walk-preview.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if sys.platform == "win32":
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")

from rag_agent.assets import MotionStore  # noqa: E402
from rag_agent.assets.gif import GifError, decode_gif  # noqa: E402
from rag_agent.assets.png import write_png  # noqa: E402
from rag_agent.config import load_settings  # noqa: E402

BACKGROUND = (245, 245, 247, 255)
GROUND = (205, 208, 214, 255)


class Canvas:
    """Простой RGBA-холст."""

    def __init__(self, width: int, height: int, color: tuple[int, int, int, int]) -> None:
        self.width = width
        self.height = height
        self.pixels = bytearray(bytes(color) * (width * height))

    def fill_rect(self, x: int, y: int, w: int, h: int, color: tuple[int, int, int, int]) -> None:
        row = bytes(color) * w
        for offset in range(h):
            target_y = y + offset
            if not 0 <= target_y < self.height:
                continue
            start = (target_y * self.width + max(0, x)) * 4
            end = (target_y * self.width + min(self.width, x + w)) * 4
            self.pixels[start:end] = row[: end - start]

    def blit(self, rgba: bytes, src_w: int, src_h: int, x: int, y: int, scale: int = 1) -> None:
        self.blit_region(rgba, src_w, src_h, 0, 0, src_w, src_h, x, y, scale)

    def blit_region(
        self,
        rgba: bytes,
        src_w: int,
        src_h: int,
        region_x: int,
        region_y: int,
        region_w: int,
        region_h: int,
        x: int,
        y: int,
        scale: int = 1,
    ) -> None:
        """Скопировать прямоугольный кусок изображения (альфа 0 пропускается)."""
        for row_index in range(region_h):
            source_y = region_y + row_index
            if source_y >= src_h:
                break
            target_y = y + row_index * scale
            if not 0 <= target_y < self.height:
                continue
            for column_index in range(region_w):
                source_x = region_x + column_index
                if source_x >= src_w:
                    break
                source = (source_y * src_w + source_x) * 4
                alpha = rgba[source + 3]
                if alpha == 0:
                    continue
                red, green, blue = rgba[source], rgba[source + 1], rgba[source + 2]
                for dy in range(scale):
                    target_row = target_y + dy
                    if not 0 <= target_row < self.height:
                        continue
                    for dx in range(scale):
                        target_x = x + column_index * scale + dx
                        if not 0 <= target_x < self.width:
                            continue
                        index = (target_row * self.width + target_x) * 4
                        self.pixels[index] = red
                        self.pixels[index + 1] = green
                        self.pixels[index + 2] = blue
                        self.pixels[index + 3] = 255

    def to_bytes(self) -> bytes:
        return bytes(self.pixels)


def opaque_bbox(frames: list) -> tuple[int, int, int, int]:
    """Общая рамка непрозрачных пикселей по всем кадрам набора."""
    min_x, min_y = 10**9, 10**9
    max_x = max_y = -1
    for frame in frames:
        width, height = frame.width, frame.height
        pixels = frame.rgba
        for y in range(height):
            row = y * width * 4
            for x in range(width):
                if pixels[row + x * 4 + 3]:
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
                    if y < min_y:
                        min_y = y
                    if y > max_y:
                        max_y = y
    if max_x < 0:
        return 0, 0, frames[0].width, frames[0].height
    return min_x, min_y, max_x + 1, max_y + 1


def pick(frames: list, positions: list[int]) -> list:
    return [frames[index] for index in positions if 0 <= index < len(frames)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Раскадровка движения пса в PNG.")
    parser.add_argument("--out", type=Path, default=PROJECT_ROOT / "docs" / "walk-preview.png")
    parser.add_argument("--scale", type=int, default=1, choices=[1, 2])
    args = parser.parse_args(argv)

    settings = load_settings()
    store = MotionStore(settings.paths.motion)
    clips = {clip.clip_id: clip for clip in store.list()}
    if "walk" not in clips or "paw" not in clips:
        print("Нет наборов walk/paw. Сначала: python scripts/add_motion.py --import-inbox")
        return 1

    try:
        walk_info, walk_frames = decode_gif(clips["walk"].source)
        paw_info, paw_frames = decode_gif(clips["paw"].source)
    except GifError as exc:
        print(f"Не удалось разобрать GIF: {exc}")
        return 1

    frame_w, frame_h = walk_info.width, walk_info.height
    scale = args.scale
    walk_positions = [0, 4, 8, 12, 16, 20]
    paw_positions = [0, 12, 24, 36]

    # Обрезаем пустые поля: пёс занимает не весь кадр 384x256.
    walk_box = opaque_bbox(walk_frames)
    paw_box = opaque_bbox(paw_frames)

    walk_crop_w = walk_box[2] - walk_box[0]
    walk_crop_h = walk_box[3] - walk_box[1]
    paw_crop_w = paw_box[2] - paw_box[0]
    paw_crop_h = paw_box[3] - paw_box[1]

    margin = 14
    gap = 10
    walk_step = walk_crop_w * scale + gap
    paw_step = paw_crop_w * scale + gap

    width = max(len(walk_positions) * walk_step, len(paw_positions) * paw_step) + margin * 2
    height = (walk_crop_h + paw_crop_h) * scale + margin * 3
    canvas = Canvas(width, height, BACKGROUND)

    # Верхний ряд: ходьба
    x = margin
    for frame in pick(walk_frames, walk_positions):
        canvas.blit_region(
            frame.rgba, frame_w, frame_h,
            walk_box[0], walk_box[1], walk_crop_w, walk_crop_h,
            x, margin + walk_crop_h * scale - 26 * scale, scale,
        )
        x += walk_step

    # Нижний ряд: поднятая лапа
    second_row = margin * 2 + walk_crop_h * scale
    x = margin
    for frame in pick(paw_frames, paw_positions):
        canvas.blit_region(
            frame.rgba, frame_w, frame_h,
            paw_box[0], paw_box[1], paw_crop_w, paw_crop_h,
            x, second_row + paw_crop_h * scale - 26 * scale, scale,
        )
        x += paw_step

    # Линия «пола» под обоими рядами
    canvas.fill_rect(margin, margin + walk_crop_h * scale - 24 * scale, width - margin * 2, 3, GROUND)
    canvas.fill_rect(
        margin,
        second_row + paw_crop_h * scale - 24 * scale,
        width - margin * 2,
        3,
        GROUND,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_png(args.out, width, height, canvas.to_bytes())
    print(f"Готово: {args.out} ({width}x{height})")
    print(f"  верхний ряд: walk, кадры {walk_positions}")
    print(f"  нижний ряд : paw, кадры {paw_positions}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
