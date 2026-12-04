"""Тесты персонажа: движение, кадры, пользовательские аватары."""

from __future__ import annotations

import base64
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

from rag_agent.agent import AgentPresence, AgentState, HeadlessRenderer, LinearMotion, Point  # noqa: E402
from rag_agent.assets import AvatarError, AvatarStore  # noqa: E402
from rag_agent.config import AgentSettings, load_settings  # noqa: E402

TMP_ROOT = PROJECT_ROOT / ".h" / "tmp"

# 1x1 PNG
PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def make_temp_dir() -> Path:
    from rag_agent.utils.paths import ensure_dir

    ensure_dir(TMP_ROOT)
    path = TMP_ROOT / f"case-{uuid.uuid4().hex[:12]}"
    path.mkdir()
    return path


class MotionTests(unittest.TestCase):
    def test_moves_at_configured_speed(self):
        motion = LinearMotion(AgentSettings(walk_speed_px_per_second=100.0))
        motion.move_to(100, 0)
        pose = motion.update(0.5)
        self.assertAlmostEqual(pose.position.x, 50.0, places=3)
        self.assertEqual(pose.state, AgentState.WALK)

    def test_reaches_target_and_stops(self):
        motion = LinearMotion(AgentSettings(walk_speed_px_per_second=100.0))
        motion.move_to(100, 0)
        pose = motion.update(5.0)
        self.assertEqual(pose.position, Point(100.0, 0.0))
        self.assertEqual(pose.state, AgentState.IDLE)

    def test_facing_flips(self):
        motion = LinearMotion(AgentSettings(walk_speed_px_per_second=100.0), start=Point(100, 0))
        motion.move_to(0, 0)
        pose = motion.update(0.1)
        self.assertEqual(pose.facing, -1)

    def test_bob_stays_small(self):
        motion = LinearMotion(AgentSettings(walk_speed_px_per_second=200.0))
        motion.move_to(1000, 0)
        for _ in range(20):
            pose = motion.update(0.05)
            self.assertLessEqual(abs(pose.bob), 3.0)

    def test_rejects_bad_speed(self):
        with self.assertRaises(ValueError):
            LinearMotion(AgentSettings(walk_speed_px_per_second=0))

    def test_rejects_negative_dt(self):
        motion = LinearMotion()
        with self.assertRaises(ValueError):
            motion.update(-1)


class PresenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        base = load_settings()
        self.settings = replace(
            base,
            paths=replace(base.paths, avatars=self.tmp / "avatars"),
            agent=AgentSettings(walk_speed_px_per_second=100.0, default_avatar="default"),
        ).ensure_dirs()

    def test_tick_draws_frame(self):
        renderer = HeadlessRenderer()
        presence = AgentPresence(self.settings, renderer=renderer)
        frame = presence.tick(0.1)
        self.assertEqual(frame.avatar, "default")
        self.assertIsNone(frame.image)  # авaтара ещё нет
        self.assertEqual(len(renderer.frames), 1)

    def test_say_shows_bubble_and_talk_state(self):
        presence = AgentPresence(self.settings, renderer=HeadlessRenderer())
        presence.say("Привет, я Raggy", seconds=2.0)
        frame = presence.tick(0.5)
        self.assertEqual(frame.bubble, "Привет, я Raggy")
        self.assertEqual(frame.pose.state, AgentState.TALK)

    def test_bubble_disappears(self):
        presence = AgentPresence(self.settings, renderer=HeadlessRenderer())
        presence.say("Пока", seconds=1.0)
        presence.tick(2.0)
        frame = presence.tick(0.1)
        self.assertIsNone(frame.bubble)
        self.assertEqual(frame.pose.state, AgentState.IDLE)

    def test_custom_avatar_is_used(self):
        store = AvatarStore(self.settings.paths.avatars)
        source = self.tmp / "dog.png"
        source.write_bytes(PNG_BYTES)
        store.import_image(source, name="my-dog", kind="dog")

        presence = AgentPresence(self.settings, renderer=HeadlessRenderer())
        presence.set_avatar("my-dog")
        frame = presence.tick(0.1)
        self.assertEqual(frame.avatar, "my-dog")
        self.assertIsNotNone(frame.image)
        self.assertTrue(str(frame.image).endswith(".png"))


class PhotoPresenceTests(unittest.TestCase):
    """Связка фотографии пользователя с персонажем."""

    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        base = load_settings()
        self.settings = replace(
            base,
            paths=replace(
                base.paths,
                photos=self.tmp / "photos",
                avatars=self.tmp / "avatars",
            ),
            agent=AgentSettings(walk_speed_px_per_second=100.0, default_avatar="default"),
        ).ensure_dirs()

    def add_photo(self):
        from rag_agent.assets import PhotoStore

        source = self.tmp / "me.png"
        source.write_bytes(PNG_BYTES)
        store = PhotoStore(self.settings.paths.photos)
        return store.import_photo(source, name="me", kind="person")

    def test_set_photo_uses_original(self):
        photo = self.add_photo()
        presence = AgentPresence(self.settings, renderer=HeadlessRenderer())
        presence.set_photo("me")

        frame = presence.tick(0.1)
        self.assertEqual(frame.avatar, "me")
        self.assertEqual(frame.image, photo.original)
        self.assertEqual(frame.frames, ())
        self.assertEqual(presence.photo_frames(), ())

    def test_frames_appear_after_reload(self):
        photo = self.add_photo()
        frames_dir = photo.frames_dir
        for index in range(2):
            (frames_dir / f"frame_{index:03d}.png").write_bytes(PNG_BYTES)

        presence = AgentPresence(self.settings, renderer=HeadlessRenderer())
        presence.set_photo("me")
        loaded = presence.reload_frames()

        self.assertEqual(len(loaded), 2)
        frame = presence.tick(0.1)
        self.assertEqual(len(frame.frames), 2)
        self.assertTrue(all(str(path).endswith(".png") for path in frame.frames))

    def test_unknown_photo_raises(self):
        presence = AgentPresence(self.settings, renderer=HeadlessRenderer())
        with self.assertRaises(ValueError):
            presence.set_photo("nope")


class AvatarStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = AvatarStore(self.tmp / "avatars", max_bytes=1024)

    def test_import_and_get(self):
        source = self.tmp / "puppy.png"
        source.write_bytes(PNG_BYTES)
        avatar = self.store.import_image(source, name="Puppy", kind="dog")

        self.assertEqual(avatar.name, "puppy")
        self.assertEqual(avatar.kind, "dog")
        self.assertTrue(avatar.image.exists())

        loaded = self.store.get("puppy")
        self.assertEqual(loaded.metadata["kind"], "dog")
        self.assertEqual(len(self.store.list()), 1)

    def test_rejects_wrong_content(self):
        fake = self.tmp / "fake.png"
        fake.write_bytes(b"not a png at all")
        with self.assertRaises(AvatarError):
            self.store.import_image(fake)

    def test_rejects_bad_extension(self):
        source = self.tmp / "image.gif"
        source.write_bytes(PNG_BYTES)
        with self.assertRaises(AvatarError):
            self.store.import_image(source)

    def test_rejects_too_big(self):
        source = self.tmp / "big.png"
        source.write_bytes(PNG_BYTES + b"0" * 2048)
        with self.assertRaises(AvatarError):
            self.store.import_image(source)

    def test_duplicate_needs_overwrite(self):
        source = self.tmp / "cat.png"
        source.write_bytes(PNG_BYTES)
        self.store.import_image(source, name="pet", kind="cat")
        with self.assertRaises(AvatarError):
            self.store.import_image(source, name="pet", kind="cat")
        replaced = self.store.import_image(source, name="pet", kind="cat", overwrite=True)
        self.assertEqual(replaced.name, "pet")


if __name__ == "__main__":
    unittest.main(verbosity=2)
