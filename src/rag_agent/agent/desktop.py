"""Поведение пса на рабочем столе.

Сценарий целиком:

* спит, пока его не позовут;
* по команде просыпается (короткая анимация) и ждёт;
* «найди файл X» — идёт к файлу по экрану;
* «исправь файл X» — ходит вдоль файла и поднимает лапу на каждом шаге;
* клик по псу — открывает окно, где можно дать команду.

Модуль не знает ни про Qt, ни про то, как рисовать: он двигает персонажа
через :class:`AgentPresence` и отдаёт кадры отрисовщику. Всё, что связано
с реальным экраном (позиции иконок, окно), приходит снаружи через
:class:`~rag_agent.agent.commands.CommandWindow` и локатор файлов.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol, runtime_checkable

from .commands import (
    Command,
    CommandRequest,
    CommandWindow,
    FileRef,
    HeadlessCommandWindow,
    Intent,
    parse_command,
)
from .presence import AgentPresence
from .renderer import RenderFrame
from .state import AgentState


@runtime_checkable
class FileLocator(Protocol):
    """Где файл на экране. Реализуется GUI-слоем."""

    def locate(self, query: str) -> FileRef | None: ...


@dataclass(frozen=True, slots=True)
class CommandResult:
    """Итог обработки команды."""

    command: Command
    message: str
    file: FileRef | None = None


@dataclass
class DesktopAgent:
    """Пёс-компаньон: сон, пробуждение, ходьба к файлам, окно команд."""

    presence: AgentPresence
    window: CommandWindow | None = None
    locator: FileLocator | None = None
    ask: Callable[[str], str] | None = None
    # Смещение: пёс встаёт рядом с иконкой, а не поверх неё
    stand_offset: tuple[float, float] = (0.0, 40.0)
    _pending: deque[Callable[[], None]] = field(default_factory=deque, repr=False)
    _sleeping: bool = field(default=False, repr=False)
    _last_result: CommandResult | None = field(default=None, repr=False)

    # ------------------------------------------------------------------ сон/пробуждение
    @property
    def is_sleeping(self) -> bool:
        return self._sleeping

    @property
    def state(self) -> AgentState:
        return self.presence.pose.state

    def sleep(self) -> None:
        """Уснуть. Любая команда разбудит."""
        self._pending.clear()
        self._sleeping = True
        self.presence.motion.set_state(AgentState.SLEEP)

    def wake(self) -> None:
        """Проснуться: короткая анимация пробуждения, потом покой."""
        if not self._sleeping and self.presence.one_shot is AgentState.WAKE:
            return
        self._sleeping = False
        self.presence.play_once(AgentState.WAKE, then=AgentState.IDLE)

    def paw(self) -> None:
        """Поднять лапу (короткий жест)."""
        self.presence.play_once(AgentState.PAW, then=AgentState.IDLE)

    # ------------------------------------------------------------------ движение
    def go_to_file(self, ref: FileRef, *, on_arrive: Callable[[], None] | None = None) -> None:
        """Подойти к файлу; по прибытии — поднять лапу и выполнить ``on_arrive``."""
        self._sleeping = False
        target_x = ref.left + self.stand_offset[0]
        target_y = ref.position[1] + self.stand_offset[1]
        self.presence.motion.move_to(target_x, target_y)

        def arrive() -> None:
            self.paw()
            if on_arrive is not None:
                on_arrive()

        self._pending.append(arrive)

    def edit_file(self, ref: FileRef, *, steps: int = 3) -> None:
        """Ходить вдоль файла и поднимать лапу на каждой остановке."""
        self._sleeping = False
        y = ref.position[1] + self.stand_offset[1]
        stops = max(1, steps)
        points: list[tuple[float, float]] = []
        for index in range(stops):
            ratio = 0.0 if stops == 1 else index / (stops - 1)
            points.append((ref.left + ref.width * ratio, y))

        self.presence.motion.walk_path(points)
        for _ in range(stops):
            self._pending.append(self.paw)

    def walk_path(self, points: list[tuple[float, float]]) -> None:
        self._sleeping = False
        self.presence.motion.walk_path(points)

    # ------------------------------------------------------------------ команды
    def click(self, point: tuple[float, float] | None = None) -> CommandResult | None:
        """Клик по псу: открыть окно и выполнить команду."""
        window = self.window or HeadlessCommandWindow()
        request: CommandRequest = window.open(
            near=point,
            prompt="Что сделать?",
        )
        if request.is_empty:
            return None
        return self.run_command(request.text)

    def run_command(self, text: str) -> CommandResult:
        """Выполнить текстовую команду (то же, что вводится в окне)."""
        command = parse_command(text)
        result = self._dispatch(command)
        self._last_result = result
        return result

    def _dispatch(self, command: Command) -> CommandResult:
        if command.intent is Intent.WAKE:
            self.wake()
            return CommandResult(command, "Просыпаюсь.")

        if command.intent is Intent.SLEEP:
            self.sleep()
            return CommandResult(command, "Усыпляюсь.")

        if command.intent is Intent.FIND_FILE:
            ref = self._locate(command.query)
            if ref is None:
                return CommandResult(command, f"Не нашёл файл «{command.query}».")
            self.wake() if self._sleeping else None
            self.go_to_file(ref)
            return CommandResult(command, f"Иду к {ref.path.name}.", ref)

        if command.intent is Intent.EDIT_FILE:
            ref = self._locate(command.query)
            if ref is None:
                return CommandResult(command, f"Не нашёл файл «{command.query}».")
            self.edit_file(ref)
            return CommandResult(command, f"Правлю {ref.path.name}.", ref)

        if command.intent is Intent.ASK:
            if self.ask is None:
                return CommandResult(command, "Отвечать по документам я пока не умею.")
            try:
                answer = self.ask(command.raw)
            except Exception as exc:  # noqa: BLE001 - окно не должно падать
                return CommandResult(command, f"Ошибка: {exc}")
            self.presence.say(answer, seconds=8.0)
            return CommandResult(command, answer)

        return CommandResult(command, "Не понял команду.")

    def _locate(self, query: str) -> FileRef | None:
        if self.locator is None or not query:
            return None
        return self.locator.locate(query)

    # ------------------------------------------------------------------ цикл
    def tick(self, dt_seconds: float) -> RenderFrame:
        """Один кадр: двинуть персонажа и выполнить отложенные действия."""
        frame = self.presence.tick(dt_seconds)

        if (
            self._pending
            and not self.presence.motion.is_moving
            and self.presence.one_shot is None
        ):
            action = self._pending.popleft()
            action()

        return frame

    def close(self) -> None:
        if self.window is not None:
            self.window.close()
        self.presence.close()


class SimpleFileLocator:
    """Локатор для тестов и простых сценариев: файл -> заданные координаты."""

    def __init__(self, root: Path | str, positions: dict[str, tuple[float, float]]) -> None:
        self.root = Path(root)
        self.positions = positions

    def locate(self, query: str) -> FileRef | None:
        if not query:
            return None
        name = Path(query).name
        for candidate in self.root.rglob(name):
            if not candidate.is_file():
                continue
            position = self.positions.get(name, (100.0, 100.0))
            return FileRef(path=candidate, position=position, width=48.0, height=48.0)
        return None


__all__ = [
    "CommandResult",
    "DesktopAgent",
    "FileLocator",
    "SimpleFileLocator",
]
