"""Тесты библиотеки движений и связки с персонажем."""

from __future__ import annotations

import shutil
import sys
import unittest
import uuid
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from rag_agent.agent import AgentPresence, AgentState, HeadlessRenderer, MotionLibrary, frame_at  # noqa: E402
from rag_agent.assets import MotionStore  # noqa: E402
from rag_agent.config import AgentSettings, load_settings  # noqa: E402
from rag_agent.utils.paths import ensure_dir  # noqa: E402

TMP_ROOT = PROJECT_ROOT / ".h" / "tmp"


def make_temp_dir() -> Path:
    ensure_dir(TMP_ROOT)
    path = TMP_ROOT / f"case-{uuid.uuid4().hex[:12]}"
    path.mkdir()
    return path


def make_png(width: int, height: int) -> bytes:
    import struct

    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", 13)
        + b"IHDR"
        + struct.pack(">II", width, height)
        + b"\x08\x02\x00\x00\x00"
        + b"\x00" * 4
    )


def add_frames_clip(store: MotionStore, tmp: Path, name: str, states: list[str], count: int) -> None:
    frames_dir = tmp / f"{name}_src"
    frames_dir.mkdir(exist_ok=True)
    for index in range(count):
        (frames_dir / f"src_{index}.png").write_bytes(make_png(64, 64))
    store.import_frames(frames_dir, name=name, states=states, fps=20, overwrite=True)


class FrameAtTests(unittest.TestCase):
    def test_empty_frames(self):
        path, index = frame_at((), 0.5)
        self.assertIsNone(path)
        self.assertEqual(index, 0)

    def test_phase_maps_to_index(self):
        frames = tuple(Path(f"f{i}.png") for i in range(4))
        self.assertEqual(frame_at(frames, 0.0)[1], 0)
        self.assertEqual(frame_at(frames, 0.3)[1], 1)
        self.assertEqual(frame_at(frames, 0.6)[1], 2)
        self.assertEqual(frame_at(frames, 1.0)[1], 0)  # фаза 1.0 == 0.0 цикл


class MotionLibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = MotionStore(self.tmp / "motion")
        add_frames_clip(self.store, self.tmp, "walk", ["walk"], 6)
        add_frames_clip(self.store, self.tmp, "sleep", ["sleep"], 4)
        add_frames_clip(self.store, self.tmp, "gesture", ["talk", "think"], 3)
        self.library = MotionLibrary.load(self.store)

    def test_states_are_mapped(self):
        self.assertEqual(
            [state.value for state in self.library.states],
            ["sleep", "talk", "think", "walk"],
        )

    def test_one_clip_covers_several_states(self):
        self.assertEqual(self.library.clip_for(AgentState.TALK).clip_id, "gesture")
        self.assertEqual(self.library.clip_for(AgentState.THINK).clip_id, "gesture")

    def test_unknown_state_has_no_frames(self):
        add_frames_clip(self.store, self.tmp, "idle_clip", ["idle"], 2)
        library = MotionLibrary.load(self.store)
        self.assertEqual(library.frames_for(AgentState.IDLE)[0].name, "frame_0000.png")

    def test_describe(self):
        lines = self.library.describe()
        self.assertTrue(any("walk" in line for line in lines))
        self.assertEqual(len(lines), 4)


class PresenceMotionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        base = load_settings()
        self.settings = replace(
            base,
            paths=replace(base.paths, motion=self.tmp / "motion", photos=self.tmp / "photos"),
            agent=AgentSettings(walk_speed_px_per_second=200.0, default_avatar="default"),
        ).ensure_dirs()

    def test_motion_frames_follow_state(self):
        store = MotionStore(self.settings.paths.motion)
        add_frames_clip(store, self.tmp, "walk", ["walk"], 8)
        add_frames_clip(store, self.tmp, "sleep", ["sleep"], 3)

        presence = AgentPresence(self.settings, renderer=HeadlessRenderer())
        library = presence.load_motions()
        self.assertEqual(len(library.clips), 2)

        presence.move_to(1000, 0)
        frame = presence.tick(0.1)
        self.assertEqual(frame.pose.state, AgentState.WALK)
        self.assertEqual(len(frame.frames), 8)
        self.assertLess(frame.frame_index, 8)

        presence.sleep()
        frame = presence.tick(0.1)
        self.assertEqual(frame.pose.state, AgentState.SLEEP)
        self.assertEqual(len(frame.frames), 3)

    def test_without_library_falls_back_to_static_image(self):
        presence = AgentPresence(self.settings, renderer=HeadlessRenderer())
        frame = presence.tick(0.1)
        self.assertEqual(frame.frames, ())
        self.assertIsNone(frame.image)


if __name__ == "__main__":
    unittest.main(verbosity=2)
