"""Тесты поведения пса: команды, сон, ходьба к файлу, жест лапой."""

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

from rag_agent.agent import (  # noqa: E402
    AgentPresence,
    AgentState,
    DesktopAgent,
    FileRef,
    HeadlessCommandWindow,
    HeadlessRenderer,
    Intent,
    SimpleFileLocator,
    parse_command,
)
from rag_agent.assets import MotionStore  # noqa: E402
from rag_agent.config import AgentSettings, load_settings  # noqa: E402
from rag_agent.utils.paths import ensure_dir  # noqa: E402

TMP_ROOT = PROJECT_ROOT / ".h" / "tmp"


def make_temp_dir() -> Path:
    ensure_dir(TMP_ROOT)
    path = TMP_ROOT / f"case-{uuid.uuid4().hex[:12]}"
    path.mkdir()
    return path


def make_png(w: int, h: int) -> bytes:
    import struct

    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", 13)
        + b"IHDR"
        + struct.pack(">II", w, h)
        + b"\x08\x02\x00\x00\x00"
        + b"\x00" * 4
    )


def add_clip(store: MotionStore, tmp: Path, name: str, state: str, count: int, fps: float = 20) -> None:
    folder = tmp / f"{name}_src"
    folder.mkdir(exist_ok=True)
    for index in range(count):
        (folder / f"f{index}.png").write_bytes(make_png(32, 32))
    store.import_frames(folder, name=name, states=[state], fps=fps, overwrite=True)


class ParseCommandTests(unittest.TestCase):
    def test_wake_and_sleep(self):
        self.assertIs(parse_command("проснись").intent, Intent.WAKE)
        self.assertIs(parse_command("спи").intent, Intent.SLEEP)
        self.assertIs(parse_command("усни").intent, Intent.SLEEP)

    def test_find_file(self):
        command = parse_command("найди файл отчёт.docx")
        self.assertIs(command.intent, Intent.FIND_FILE)
        self.assertEqual(command.query, "отчёт.docx")

    def test_bare_filename_is_find(self):
        command = parse_command("invoice_2026.pdf")
        self.assertIs(command.intent, Intent.FIND_FILE)
        self.assertEqual(command.query, "invoice_2026.pdf")

    def test_edit_file(self):
        command = parse_command("исправь файл notes.md")
        self.assertIs(command.intent, Intent.EDIT_FILE)
        self.assertEqual(command.query, "notes.md")

    def test_question_goes_to_rag(self):
        command = parse_command("сколько стоит ноутбук")
        self.assertIs(command.intent, Intent.ASK)
        self.assertEqual(command.argument, "сколько стоит ноутбук")

    def test_empty(self):
        self.assertIs(parse_command("   ").intent, Intent.UNKNOWN)


class DesktopAgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)

        base = load_settings()
        self.settings = replace(
            base,
            paths=replace(base.paths, motion=self.tmp / "motion", photos=self.tmp / "photos"),
            agent=AgentSettings(walk_speed_px_per_second=400.0, default_avatar="default"),
        ).ensure_dirs()

        store = MotionStore(self.settings.paths.motion)
        add_clip(store, self.tmp, "walk", "walk", 4)
        add_clip(store, self.tmp, "sleep", "sleep", 3)
        add_clip(store, self.tmp, "wake", "wake", 2, fps=10)
        add_clip(store, self.tmp, "paw", "paw", 2, fps=10)

        self.presence = AgentPresence(self.settings, renderer=HeadlessRenderer())
        self.presence.load_motions()

        # Файл для поиска
        self.docs = self.tmp / "docs"
        ensure_dir(self.docs)
        self.doc = self.docs / "отчёт.md"
        self.doc.write_text("данные", encoding="utf-8")

        self.locator = SimpleFileLocator(self.tmp, {"отчёт.md": (300.0, 200.0)})
        self.window = HeadlessCommandWindow(scripted=["исправь файл отчёт.md"])
        self.agent = DesktopAgent(
            self.presence,
            window=self.window,
            locator=self.locator,
        )

    def run_frames(self, seconds: float = 5.0, dt: float = 0.1) -> None:
        steps = int(seconds / dt)
        for _ in range(steps):
            self.agent.tick(dt)

    def test_starts_idle(self):
        self.assertFalse(self.agent.is_sleeping)
        frame = self.agent.tick(0.1)
        self.assertEqual(frame.pose.state, AgentState.IDLE)

    def test_sleep_and_wake(self):
        self.agent.sleep()
        self.assertTrue(self.agent.is_sleeping)
        self.assertEqual(self.agent.tick(0.1).pose.state, AgentState.SLEEP)

        self.agent.wake()
        self.assertFalse(self.agent.is_sleeping)
        self.assertEqual(self.agent.tick(0.05).pose.state, AgentState.WAKE)

        # Пробуждение короткое (2 кадра / 10 fps = 0.2 с) — потом покой
        self.run_frames(1.0)
        self.assertEqual(self.presence.pose.state, AgentState.IDLE)
        self.assertIsNone(self.presence.one_shot)

    def test_command_wakes_up(self):
        self.agent.sleep()
        result = self.agent.run_command("проснись")
        self.assertIn("Просыпаюсь", result.message)
        self.assertFalse(self.agent.is_sleeping)

    def test_find_file_walks_and_raises_paw(self):
        result = self.agent.run_command("найди файл отчёт.md")
        self.assertTrue(result.message.startswith("Иду"))
        self.assertIsNotNone(result.file)

        # Идёт к файлу
        self.run_frames(0.2)
        self.assertEqual(self.presence.pose.state, AgentState.WALK)

        # Дошёл — лапа, затем покой
        self.run_frames(5.0)
        start = (self.presence.pose.position.x, self.presence.pose.position.y)
        self.assertAlmostEqual(start[0], 300.0, delta=2.0)
        self.assertAlmostEqual(start[1], 240.0, delta=2.0)
        self.assertIsNone(self.presence.one_shot)

    def test_edit_file_walks_along_and_paws(self):
        result = self.agent.run_command("исправь файл отчёт.md")
        self.assertIn("Правлю", result.message)

        self.run_frames(8.0)
        # Прошёл вдоль файла: от левого края до правого
        self.assertGreaterEqual(self.presence.pose.position.x, 340.0)
        self.assertIsNone(self.presence.one_shot)

    def test_click_opens_window_and_runs_command(self):
        result = self.agent.click(point=(500.0, 400.0))
        self.assertIsNotNone(result)
        self.assertEqual(self.window.opened, 1)
        self.assertEqual(self.window.prompts[0], "Что сделать?")
        self.assertIn("Правлю", result.message)

    def test_click_with_empty_input_returns_none(self):
        window = HeadlessCommandWindow(scripted=[""])
        agent = DesktopAgent(self.presence, window=window, locator=self.locator)
        self.assertIsNone(agent.click())

    def test_unknown_file(self):
        result = self.agent.run_command("найди файл нет_такого.txt")
        self.assertIn("Не нашёл", result.message)
        self.assertIsNone(result.file)

    def test_ask_uses_callback(self):
        agent = DesktopAgent(
            self.presence,
            ask=lambda question: f"Ответ на: {question}",
        )
        result = agent.run_command("сколько стоит ноутбук")
        self.assertIn("Ответ на", result.message)

    def test_ask_without_callback(self):
        result = self.agent.run_command("сколько стоит ноутбук")
        self.assertIn("не умею", result.message)

    def test_walk_along_path(self):
        self.agent.walk_path([(100.0, 100.0), (200.0, 100.0), (200.0, 200.0)])
        self.run_frames(6.0)
        position = self.presence.pose.position
        self.assertAlmostEqual(position.x, 200.0, delta=2.0)
        self.assertAlmostEqual(position.y, 200.0, delta=2.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
