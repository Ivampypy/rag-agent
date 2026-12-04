#!/usr/bin/env python
"""Живая демонстрация пса на рабочем столе (окно поверх всех окон).

Никаких зависимостей: только стандартный tkinter и PNG-кадры, которые уже
лежат в data/assets/motion/<id>/frames/.

Запуск:

    python scripts/run_dog.py                 # пёс спит, кликните по нему
    python scripts/run_dog.py --scenario      # автопрогон: сон -> пробуждение -> ходьба -> лапа
    python scripts/run_dog.py --selftest      # проверка без интерактива (для CI)

Управление:

    левый клик по псу   — окно команд
    правый клик         — меню: разбудить / усыпить / демо / выход
    команды в окне      — «проснись», «спи», «найди файл X», «исправь файл X», вопрос
"""

from __future__ import annotations

import argparse
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from rag_agent.agent import (  # noqa: E402
    AgentPresence,
    CommandRequest,
    DesktopAgent,
    FileRef,
    SimpleFileLocator,
)
from rag_agent.config import load_settings  # noqa: E402

# Цвет-ключ прозрачности: в кадрах GIF альфа только 0 или 255,
# поэтому ключ работает чисто, без ореолов.
TRANSPARENT_KEY = "#ff00ff"


class DogWindow(tk.Tk):
    """Окно без рамки с анимированным псом."""

    def __init__(self, *, scenario: bool = False) -> None:
        super().__init__()
        self.settings = load_settings()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        try:
            self.attributes("-transparentcolor", TRANSPARENT_KEY)
        except tk.TclError:
            pass  # не Windows — фон останется непрозрачным
        self.configure(bg=TRANSPARENT_KEY)

        self.presence = AgentPresence(self.settings)
        library = self.presence.load_motions()
        if not library.clips:
            print("Нет наборов движения. Сначала: python scripts/add_motion.py --import-inbox")
            raise SystemExit(1)

        self.agent = DesktopAgent(
            self.presence,
            window=self,
            locator=SimpleFileLocator(PROJECT_ROOT, {}),
            ask=self._ask_documents,
        )
        self._image_cache: dict[str, tk.PhotoImage] = {}
        self._photo: tk.PhotoImage | None = None
        self._frame_path: Path | None = None
        self._running = True
        self._scenario = scenario
        self._log: list[str] = []
        self._closed = False

        self.label = tk.Label(self, bg=TRANSPARENT_KEY, bd=0, highlightthickness=0)
        self.label.pack()
        self.label.bind("<Button-1>", self._on_left_click)
        self.label.bind("<Button-3>", self._on_right_click)

        self._place_window()
        self.agent.sleep()
        self._build_menu()
        self.after(16, self._tick)

        if scenario:
            self.after(700, self._run_scenario)

    # ---------------------------------------------------------------- анимация
    def _frames_dir(self) -> Path:
        return self.settings.paths.motion

    def _prepare(self, path: Path) -> tk.PhotoImage | None:
        key = str(path)
        if key in self._image_cache:
            return self._image_cache[key]
        try:
            image = tk.PhotoImage(file=key)
        except tk.TclError:
            return None
        # Кадры 384x256 — уменьшаем вдвое, чтобы пёс не занимал пол-экрана.
        if image.width() > 260:
            image = image.subsample(2, 2)
        self._image_cache[key] = image
        return image

    def _tick(self) -> None:
        if not self._running:
            return

        frame = self.agent.tick(0.016)

        if frame.frames:
            index = min(frame.frame_index, len(frame.frames) - 1)
            path = frame.frames[index]
            if path != self._frame_path:
                image = self._prepare(path)
                if image is not None:
                    self.label.configure(image=image)
                    self._photo = image
                    self._frame_path = path
                self._update_title(frame)
        self._place_window(frame.pose.position.x, frame.pose.position.y)
        self.after(16, self._tick)

    def _place_window(self, x: float | None = None, y: float | None = None) -> None:
        if x is None:
            x = 200.0
        if y is None:
            y = 400.0
        width = self.label.winfo_reqwidth() or 192
        height = self.label.winfo_reqheight() or 128
        left = int(max(0, min(x, self.winfo_screenwidth() - width)))
        top = int(max(0, min(y, self.winfo_screenheight() - height)))
        self.geometry(f"+{left}+{top}")

    def _update_title(self, frame) -> None:
        # Заголовка у окна нет, поэтому статус печатаем в консоль при смене
        status = f"{frame.pose.state.value} @ {int(frame.pose.position.x)}"
        if not self._log or self._log[-1] != status:
            self._log.append(status)
            if len(self._log) > 200:
                self._log.pop(0)

    # ---------------------------------------------------------------- команды
    def open(self, *, near=None, prompt: str = "") -> CommandRequest:  # noqa: A003 - протокол
        """Окно ввода команды (протокол CommandWindow)."""
        return self._ask_dialog(prompt or "Что сделать?")

    def _ask_dialog(self, prompt: str) -> CommandRequest:
        dialog = tk.Toplevel(self)
        dialog.title("Команда псу")
        dialog.attributes("-topmost", True)
        dialog.resizable(False, False)

        ttk.Label(dialog, text=prompt, padding=8).pack(anchor="w")
        entry = ttk.Entry(dialog, width=46)
        entry.pack(padx=8, pady=4, fill="x")
        entry.insert(0, "")
        entry.focus_set()

        hint = ttk.Label(
            dialog,
            text="например: проснись · спи · найди файл notes.md · исправь файл notes.md",
            padding=(8, 0, 8, 6),
            foreground="#666666",
        )
        hint.pack(anchor="w")

        result = {"text": ""}

        def submit(_event=None) -> None:
            result["text"] = entry.get()
            dialog.destroy()

        def cancel(_event=None) -> None:
            result["text"] = ""
            dialog.destroy()

        buttons = ttk.Frame(dialog, padding=8)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Отправить", command=submit).pack(side="right")
        ttk.Button(buttons, text="Отмена", command=cancel).pack(side="right", padx=6)

        entry.bind("<Return>", submit)
        dialog.bind("<Escape>", cancel)
        dialog.transient(self)
        self.wait_window(dialog)
        return CommandRequest(text=result["text"])

    def _on_left_click(self, _event) -> None:
        self.agent.click(near=(self.winfo_x(), self.winfo_y()))
        self._echo_last()

    def _on_right_click(self, event) -> None:
        self.menu.tk_popup(event.x_root, event.y_root)

    def _build_menu(self) -> None:
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="Проснуться", command=lambda: self._command("проснись"))
        self.menu.add_command(label="Спать", command=lambda: self._command("спи"))
        self.menu.add_separator()
        self.menu.add_command(label="Пойти к файлу", command=self._walk_to_demo_file)
        self.menu.add_command(label="Исправить файл", command=self._edit_demo_file)
        self.menu.add_separator()
        self.menu.add_command(label="Выход", command=self.close)

    def _command(self, text: str) -> None:
        result = self.agent.run_command(text)
        print(f"[команда] {text} -> {result.message}")
        self._bubble(result.message)

    def _echo_last(self) -> None:
        if self.agent._last_result is not None:  # noqa: SLF001 - демо-подсветка
            print(f"[команда] {self.agent._last_result.message}")

    def _demo_target(self) -> FileRef:
        """Куда идти, если реальных иконок нет: правый нижний угол экрана."""
        return FileRef(
            path=PROJECT_ROOT / "README.md",
            position=(self.winfo_screenwidth() - 500.0, self.winfo_screenheight() - 320.0),
            width=64.0,
            height=64.0,
        )

    def _walk_to_demo_file(self) -> None:
        self.agent.go_to_file(self._demo_target())

    def _edit_demo_file(self) -> None:
        self.agent.edit_file(self._demo_target(), steps=3)

    def _bubble(self, text: str) -> None:
        self.presence.say(text, seconds=6.0)

    def _ask_documents(self, question: str) -> str:
        """Вопрос к RAG. Если индекс не собран — честно говорим об этом."""
        try:
            from rag_agent.rag import RagAgent

            answer = RagAgent(self.settings).answer(question)
            return answer.text
        except Exception as exc:  # noqa: BLE001 - демо не должно падать
            return f"Индекс недоступен: {type(exc).__name__}. Собери: python scripts/build_index.py"

    # ---------------------------------------------------------------- сценарий
    def _run_scenario(self) -> None:
        steps = [
            (400, lambda: self._command("проснись")),
            (2400, self._walk_to_demo_file),
            (1000, self._edit_demo_file),
            (6000, lambda: self._command("спи")),
        ]
        for delay, action in steps:
            self.after(delay, action)

    # ---------------------------------------------------------------- выход
    def close(self) -> None:
        if getattr(self, "_closed", False):
            return
        self._closed = True
        self._running = False
        # Иначе DesktopAgent.close() вызовет window.close() и уйдёт в рекурсию.
        self.agent.window = None
        try:
            self.agent.close()
        finally:
            self.destroy()


def run_selftest() -> int:
    """Проверка без интерактива: окно живёт 2 секунды и закрывается."""
    app = DogWindow()
    seen: list[str] = []
    app.after(100, lambda: app._command("проснись"))
    app.after(1200, lambda: app._edit_demo_file())

    def sample() -> None:
        seen.append(app.presence.pose.state.value)

    for moment in (300, 900, 1500, 1900):
        app.after(moment, sample)

    def finish() -> None:
        app.close()

    app.after(2000, finish)
    app.mainloop()
    print("состояния:", " -> ".join(seen))
    return 0 if seen else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Пёс на рабочем столе (tkinter).")
    parser.add_argument("--scenario", action="store_true", help="автопрогон сценария")
    parser.add_argument("--selftest", action="store_true", help="проверка без интерактива")
    args = parser.parse_args(argv)

    if args.selftest:
        return run_selftest()

    app = DogWindow(scenario=args.scenario)
    print("Пёс запущен. Левый клик — команда, правый — меню. Ctrl+C в консоли — выход.")
    try:
        app.mainloop()
    except KeyboardInterrupt:
        app.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
