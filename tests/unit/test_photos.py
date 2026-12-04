"""Тесты хранилища фотографий и определения размеров изображений."""

from __future__ import annotations

import base64
import json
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

from rag_agent.assets import (  # noqa: E402
    ImageProbeError,
    PhotoError,
    PhotoStore,
    probe,
)
from rag_agent.utils.paths import ensure_dir  # noqa: E402

TMP_ROOT = PROJECT_ROOT / ".h" / "tmp"

# Настоящий 1x1 PNG
PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def make_temp_dir() -> Path:
    ensure_dir(TMP_ROOT)
    path = TMP_ROOT / f"case-{uuid.uuid4().hex[:12]}"
    path.mkdir()
    return path


def make_png(width: int, height: int) -> bytes:
    """PNG-заголовок с нужными размерами (данных нет, но probe и не требует)."""
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", 13)
        + b"IHDR"
        + struct.pack(">II", width, height)
        + b"\x08\x02\x00\x00\x00"
        + b"\x00" * 4
    )


def make_jpeg(width: int, height: int) -> bytes:
    """SOI + APP0 + SOF0 с заданными размерами."""
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"\x00" * 14
    sof0 = (
        b"\xff\xc0"
        + struct.pack(">H", 17)
        + b"\x08"
        + struct.pack(">HH", height, width)
        + b"\x03"
        + b"\x00" * 9
    )
    return b"\xff\xd8" + app0 + sof0


def make_webp(width: int, height: int) -> bytes:
    """RIFF/WEBP + VP8L с заданными размерами."""
    bits = ((height - 1) << 14) | (width - 1)
    payload = b"\x2f" + struct.pack("<I", bits) + b"\x00" * 7
    return (
        b"RIFF"
        + struct.pack("<I", 4 + 8 + len(payload))
        + b"WEBP"
        + b"VP8L"
        + struct.pack("<I", len(payload))
        + payload
    )


class ImageProbeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write(self, name: str, data: bytes) -> Path:
        path = self.tmp / name
        path.write_bytes(data)
        return path

    def test_png_dimensions(self):
        info = probe(self.write("a.png", make_png(640, 480)))
        self.assertEqual((info.format, info.width, info.height), ("png", 640, 480))

    def test_jpeg_dimensions(self):
        info = probe(self.write("a.jpg", make_jpeg(1920, 1080)))
        self.assertEqual((info.format, info.width, info.height), ("jpeg", 1920, 1080))

    def test_webp_dimensions(self):
        info = probe(self.write("a.webp", make_webp(800, 600)))
        self.assertEqual((info.format, info.width, info.height), ("webp", 800, 600))

    def test_real_minimal_png(self):
        info = probe(self.write("tiny.png", PNG_1X1))
        self.assertEqual((info.width, info.height), (1, 1))

    def test_garbage_raises(self):
        with self.assertRaises(ImageProbeError):
            probe(self.write("x.png", b"not an image at all"))

    def test_empty_raises(self):
        with self.assertRaises(ImageProbeError):
            probe(self.write("empty.png", b""))


class PhotoStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = PhotoStore(self.tmp / "photos", max_bytes=64 * 1024)

    def source(self, name: str, data: bytes) -> Path:
        path = self.tmp / name
        path.write_bytes(data)
        return path

    def test_import_creates_layout(self):
        photo = self.store.import_photo(self.source("me.png", make_png(640, 480)), kind="person")

        self.assertEqual(photo.photo_id, "me")
        self.assertEqual(photo.kind, "person")
        self.assertEqual((photo.width, photo.height), (640, 480))
        self.assertTrue(photo.original.exists())
        self.assertEqual(photo.original.name, "original.png")
        for sub in ("previews", "frames", "cache"):
            self.assertTrue((photo.directory / sub).is_dir(), f"нет каталога {sub}")

        metadata = json.loads((photo.directory / "photo.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["schema_version"], 1)
        self.assertEqual(metadata["animation"]["status"], "pending")
        self.assertEqual(metadata["sha256"], photo.metadata["sha256"])

    def test_original_is_not_overwritten_on_reimport(self):
        source = self.source("me.png", make_png(640, 480))
        first = self.store.import_photo(source, overwrite=True)
        again = self.store.import_photo(self.source("me2.png", make_png(800, 600)), name="me", overwrite=True)
        self.assertEqual(first.photo_id, again.photo_id)
        self.assertEqual((again.width, again.height), (800, 600))
        self.assertEqual(len(list(again.directory.glob("original.*"))), 1)

    def test_jpeg_gets_canonical_suffix(self):
        photo = self.store.import_photo(self.source("face.jpg", make_jpeg(300, 400)), kind="person")
        self.assertEqual(photo.format, "jpeg")
        self.assertEqual(photo.original.suffix, ".jpg")

    def test_rejects_wrong_extension(self):
        with self.assertRaises(PhotoError):
            self.store.import_photo(self.source("fake.gif", PNG_1X1))

    def test_rejects_content_mismatch(self):
        # Расширение .png, а внутри JPEG
        with self.assertRaises(PhotoError):
            self.store.import_photo(self.source("mismatch.png", make_jpeg(10, 10)))

    def test_rejects_unknown_kind(self):
        with self.assertRaises(PhotoError):
            self.store.import_photo(self.source("x.png", PNG_1X1), kind="alien")

    def test_rejects_oversize(self):
        big = self.source("big.png", PNG_1X1 + b"\x00" * (64 * 1024 + 10))
        with self.assertRaises(PhotoError):
            self.store.import_photo(big)

    def test_duplicate_requires_overwrite(self):
        source = self.source("dup.png", PNG_1X1)
        self.store.import_photo(source, name="dup")
        with self.assertRaises(PhotoError):
            self.store.import_photo(source, name="dup")

    def test_list_get_remove(self):
        self.store.import_photo(self.source("a.png", PNG_1X1), name="alpha", kind="dog")
        self.store.import_photo(self.source("b.png", PNG_1X1), name="beta", kind="cat")
        self.assertEqual([p.photo_id for p in self.store.list()], ["alpha", "beta"])
        self.assertTrue(self.store.exists("alpha"))
        self.assertFalse(self.store.exists("nope"))

        self.store.remove("alpha")
        self.assertEqual([p.photo_id for p in self.store.list()], ["beta"])
        with self.assertRaises(PhotoError):
            self.store.get("alpha")

    def test_animation_state_roundtrip(self):
        photo = self.store.import_photo(self.source("anim.png", PNG_1X1), name="anim")
        self.assertFalse(photo.is_animated)

        updated = self.store.set_animation(
            "anim", status="ready", engine="test-engine", frame_count=12, fps=24.0
        )
        self.assertTrue(updated.is_animated)
        self.assertEqual(updated.animation["frame_count"], 12)

        reloaded = self.store.get("anim")
        self.assertEqual(reloaded.animation["engine"], "test-engine")
        self.assertEqual(reloaded.animation["fps"], 24.0)

    def test_rejects_bad_animation_status(self):
        self.store.import_photo(self.source("s.png", PNG_1X1), name="s")
        with self.assertRaises(PhotoError):
            self.store.set_animation("s", status="dancing")

    def test_frames_dir_and_frame_files(self):
        self.store.import_photo(self.source("f.png", PNG_1X1), name="frames")
        frames = self.store.frames_dir("frames")
        self.assertTrue(frames.is_dir())

        for index in range(3):
            (frames / f"frame_{index:03d}.png").write_bytes(PNG_1X1)
        self.assertEqual(len(self.store.get("frames").frame_files()), 3)

    def test_previews_cache_dirs(self):
        self.store.import_photo(self.source("p.png", PNG_1X1), name="p")
        self.assertTrue(self.store.previews_dir("p").is_dir())
        self.assertTrue(self.store.cache_dir("p").is_dir())


if __name__ == "__main__":
    unittest.main(verbosity=2)
