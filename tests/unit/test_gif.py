"""Тесты разбора GIF, записи PNG и извлечения кадров при импорте."""

from __future__ import annotations

import shutil
import struct
import sys
import unittest
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from rag_agent.assets import MotionStore, probe  # noqa: E402
from rag_agent.assets.gif import GifError, decode_gif, read_gif_info  # noqa: E402
from rag_agent.assets.png import encode_png, write_png  # noqa: E402
from rag_agent.utils.paths import ensure_dir  # noqa: E402

TMP_ROOT = PROJECT_ROOT / ".h" / "tmp"


def make_temp_dir() -> Path:
    ensure_dir(TMP_ROOT)
    path = TMP_ROOT / f"case-{uuid.uuid4().hex[:12]}"
    path.mkdir()
    return path


def build_gif(colors: list[int], *, delay_cs: int = 10, width: int = 2, height: int = 2) -> bytes:
    """Собрать GIF из однопиксельных кадров с заданными индексами палитры.

    Палитра: 0 — чёрный, 1 — красный. Кадр 1x1 в левом верхнем углу.
    """
    data = bytearray()
    data += b"GIF89a"
    data += struct.pack("<HH", width, height)
    data += bytes([0x80, 0, 0])  # GCT, 2 записи
    data += bytes([0, 0, 0, 255, 0, 0])  # чёрный, красный

    for index in colors:
        # Graphic Control Extension: delay
        data += bytes([0x21, 0xF9, 0x04, 0x00])
        data += struct.pack("<H", delay_cs)
        data += bytes([0x00, 0x00])
        # Image Descriptor 1x1 в (0,0)
        data += bytes([0x2C])
        data += struct.pack("<HHHH", 0, 0, 1, 1)
        data += bytes([0x00])
        # LZW: min code size 2, коды clear(4) и index
        data += bytes([0x02])
        value = 4 | (index << 3)
        data += bytes([0x01, value, 0x00])

    data += bytes([0x3B])
    return bytes(data)


class GifInfoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write(self, name: str, data: bytes) -> Path:
        path = self.tmp / name
        path.write_bytes(data)
        return path

    def test_frame_count_and_delays(self):
        info = read_gif_info(self.write("a.gif", build_gif([0, 1, 1], delay_cs=5)))
        self.assertEqual(info.frame_count, 3)
        self.assertEqual(info.width, 2)
        self.assertEqual(info.height, 2)
        self.assertEqual(info.delays_ms, (50, 50, 50))
        self.assertAlmostEqual(info.average_fps, 20.0)

    def test_rejects_non_gif(self):
        with self.assertRaises(GifError):
            read_gif_info(self.write("x.gif", b"not a gif"))


class GifDecodeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_decodes_frames_with_colors(self):
        path = self.tmp / "two.gif"
        path.write_bytes(build_gif([1, 0]))

        info, frames = decode_gif(path)
        self.assertEqual(info.frame_count, 2)
        self.assertEqual(len(frames), 2)

        first = frames[0]
        self.assertEqual((first.width, first.height), (2, 2))
        self.assertEqual(len(first.rgba), 2 * 2 * 4)

        # Левый верхний пиксель — красный, остальные прозрачные
        self.assertEqual(tuple(first.rgba[0:4]), (255, 0, 0, 255))
        self.assertEqual(first.rgba[4], 0)
        self.assertEqual(first.rgba[7], 0)

        second = frames[1]
        self.assertEqual(tuple(second.rgba[0:4]), (0, 0, 0, 255))

    def test_rejects_broken_gif(self):
        path = self.tmp / "broken.gif"
        path.write_bytes(b"GIF89a" + b"\x00" * 20)
        with self.assertRaises(GifError):
            decode_gif(path)


class PngWriteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_roundtrip_dimensions(self):
        pixel = bytes([10, 20, 30, 255]) * (5 * 7)
        data = encode_png(5, 7, pixel)
        self.assertTrue(data.startswith(b"\x89PNG"))

        path = self.tmp / "p.png"
        path.write_bytes(data)
        info = probe(path)
        self.assertEqual((info.format, info.width, info.height), ("png", 5, 7))

    def test_write_creates_parents(self):
        target = self.tmp / "a" / "b" / "c.png"
        write_png(target, 1, 1, bytes([0, 0, 0, 0]))
        self.assertTrue(target.exists())

    def test_rejects_wrong_size(self):
        with self.assertRaises(ValueError):
            encode_png(2, 2, b"\x00" * 10)


class MotionGifImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = MotionStore(self.tmp / "motion")

    def test_gif_frames_are_extracted(self):
        source = self.tmp / "walk.gif"
        source.write_bytes(build_gif([0, 1, 1, 0], delay_cs=5))

        clip = self.store.import_video(source, name="walk", states=["walk"])
        self.assertEqual(clip.container if hasattr(clip, "container") else clip.metadata["container"], "gif")
        self.assertEqual(clip.frame_count, 4)
        self.assertEqual(len(clip.frames), 4)
        self.assertEqual((clip.width, clip.height), (2, 2))
        self.assertAlmostEqual(clip.fps, 20.0, places=1)
        self.assertTrue(clip.metadata["frames_extracted"])

        self.assertEqual(clip.frames[0].name, "frame_0000.png")
        info = probe(clip.frames[0])
        self.assertEqual((info.width, info.height), (2, 2))

    def test_extraction_can_be_disabled(self):
        source = self.tmp / "raw.gif"
        source.write_bytes(build_gif([0, 1]))
        clip = self.store.import_video(source, name="raw", extract_frames=False)
        self.assertEqual(clip.frame_count, 0)
        self.assertEqual(len(clip.frames), 0)
        self.assertTrue(clip.source.exists())

    def test_broken_gif_raises_motion_error(self):
        source = self.tmp / "bad.gif"
        source.write_bytes(b"GIF89a" + b"\x00" * 30)
        with self.assertRaises(Exception):
            self.store.import_video(source, name="bad")


if __name__ == "__main__":
    unittest.main(verbosity=2)
