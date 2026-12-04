"""Тесты хранилища анимаций движения."""

from __future__ import annotations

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

from rag_agent.assets import MotionError, MotionStore  # noqa: E402
from rag_agent.utils.paths import ensure_dir  # noqa: E402

TMP_ROOT = PROJECT_ROOT / ".h" / "tmp"


def make_temp_dir() -> Path:
    ensure_dir(TMP_ROOT)
    path = TMP_ROOT / f"case-{uuid.uuid4().hex[:12]}"
    path.mkdir()
    return path


def make_png(width: int, height: int) -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", 13)
        + b"IHDR"
        + struct.pack(">II", width, height)
        + b"\x08\x02\x00\x00\x00"
        + b"\x00" * 4
    )


def make_mp4() -> bytes:
    """Минимальный контейнер: ftyp на своём месте."""
    return b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00" + b"\x00" * 64


class MotionStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = MotionStore(self.tmp / "motion", max_bytes=1024 * 1024)

    def test_inbox_is_created(self):
        inbox = self.store.inbox()
        self.assertTrue(inbox.is_dir())
        self.assertEqual(inbox.name, "_inbox")

    def test_import_video(self):
        source = self.tmp / "walk.mp4"
        source.write_bytes(make_mp4())

        clip = self.store.import_video(source, name="walk", states=["walk"])
        self.assertEqual(clip.clip_id, "walk")
        self.assertEqual(clip.kind, "video")
        self.assertEqual(clip.states, ("walk",))
        self.assertTrue(clip.source.exists())
        self.assertEqual(clip.metadata["container"], "mp4")

        metadata = json.loads((clip.directory / "motion.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["schema_version"], 1)

    def test_rejects_non_video_bytes(self):
        source = self.tmp / "fake.mp4"
        source.write_bytes(b"not a video at all")
        with self.assertRaises(MotionError):
            self.store.import_video(source)

    def test_rejects_unknown_extension(self):
        source = self.tmp / "clip.txt"
        source.write_bytes(make_mp4())
        with self.assertRaises(MotionError):
            self.store.import_video(source)

    def test_import_frames(self):
        frames_dir = self.tmp / "walk_frames"
        frames_dir.mkdir()
        for index in range(5):
            (frames_dir / f"raw_{index}.png").write_bytes(make_png(320, 240))

        clip = self.store.import_frames(frames_dir, name="walk", fps=12)
        self.assertEqual(clip.kind, "frames")
        self.assertEqual(clip.frame_count, 5)
        self.assertEqual(clip.fps, 12.0)
        self.assertEqual((clip.width, clip.height), (320, 240))
        self.assertEqual(len(clip.frames), 5)
        self.assertEqual(clip.frames[0].name, "frame_0000.png")

    def test_frames_must_have_same_size(self):
        frames_dir = self.tmp / "mixed"
        frames_dir.mkdir()
        (frames_dir / "a.png").write_bytes(make_png(320, 240))
        (frames_dir / "b.png").write_bytes(make_png(640, 480))
        with self.assertRaises(MotionError):
            self.store.import_frames(frames_dir, name="mixed")

    def test_empty_frames_dir(self):
        frames_dir = self.tmp / "empty"
        frames_dir.mkdir()
        with self.assertRaises(MotionError):
            self.store.import_frames(frames_dir, name="empty")

    def test_states_validation(self):
        source = self.tmp / "x.mp4"
        source.write_bytes(make_mp4())
        with self.assertRaises(MotionError):
            self.store.import_video(source, name="x", states=["dancing"])

    def test_duplicate_and_overwrite(self):
        source = self.tmp / "dup.mp4"
        source.write_bytes(make_mp4())
        self.store.import_video(source, name="dup")
        with self.assertRaises(MotionError):
            self.store.import_video(source, name="dup")
        clip = self.store.import_video(source, name="dup", overwrite=True)
        self.assertEqual(clip.clip_id, "dup")

    def test_list_get_remove(self):
        source = self.tmp / "a.mp4"
        source.write_bytes(make_mp4())
        self.store.import_video(source, name="alpha", states=["walk"])
        self.store.import_video(source, name="beta", states=["idle"])

        clips = self.store.list()
        self.assertEqual([c.clip_id for c in clips], ["alpha", "beta"])
        self.assertTrue(self.store.exists("alpha"))

        self.store.remove("alpha")
        self.assertEqual([c.clip_id for c in self.store.list()], ["beta"])
        with self.assertRaises(MotionError):
            self.store.get("alpha")

    def test_import_inbox(self):
        inbox = self.store.inbox()
        (inbox / "run.mp4").write_bytes(make_mp4())

        frames_dir = inbox / "idle"
        frames_dir.mkdir()
        for index in range(3):
            (frames_dir / f"f{index}.png").write_bytes(make_png(64, 64))

        self.assertEqual(len(self.store.inbox_files()), 2)

        video_clip = self.store.import_video(inbox / "run.mp4")
        frames_clip = self.store.import_frames(frames_dir)
        self.assertEqual(video_clip.clip_id, "run")
        self.assertEqual(frames_clip.clip_id, "idle")
        self.assertEqual(frames_clip.frame_count, 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
