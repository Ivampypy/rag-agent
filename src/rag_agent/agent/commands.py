"""Команды пользователя: разбор текста и окно ввода.

Окно команд — единственное место, где пользователь «говорит» с псом.
Сам интерфейс подключается снаружи (протокол :class:`CommandWindow`),
а разбор текста и маршрутизация — здесь, чтобы это тестировалось без GUI.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Protocol, runtime_checkable


class Intent(str, Enum):
    """Что пользователь попросил."""

    WAKE = "wake"
    SLEEP = "sleep"
    FIND_FILE = "find_file"
    EDIT_FILE = "edit_file"
    ASK = "ask"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Command:
    """Разобранная команда."""

    raw: str
    intent: Intent
    argument: str = ""
    # Куда идти/что править — заполняется, когда найден объект на экране
    query: str = ""


@dataclass(frozen=True, slots=True)
class CommandRequest:
    """То, что вернуло окно команд."""

    text: str
    target: object | None = None

    @property
    def is_empty(self) -> bool:
        return not self.text.strip()


@runtime_checkable
class CommandWindow(Protocol):
    """Окно ввода команды (реализуется в GUI)."""

    def open(self, *, near: tuple[float, float] | None = None, prompt: str = "") -> CommandRequest: ...

    def close(self) -> None: ...


@dataclass
class HeadlessCommandWindow:
    """Заглушка окна: отдаёт заранее заданные ответы по очереди."""

    scripted: list[str] = field(default_factory=list)
    opened: int = 0
    is_open: bool = False
    prompts: list[str] = field(default_factory=list)

    def open(self, *, near: tuple[float, float] | None = None, prompt: str = "") -> CommandRequest:
        self.opened += 1
        self.is_open = True
        self.prompts.append(prompt)
        text = self.scripted.pop(0) if self.scripted else ""
        self.is_open = False
        return CommandRequest(text=text)

    def close(self) -> None:
        self.is_open = False


_WAKE_WORDS = ("проснись", "просыпайся", "вставай", "wake", "wake up")
_SLEEP_WORDS = ("спи", "усни", "спать", "sleep", "отдыхай")
_FIND_PREFIXES = ("найди файл", "найди", "where is", "find")
_EDIT_PREFIXES = ("исправь файл", "исправь", "правь", "edit file", "edit")
_FILENAME = re.compile(
    r"[\w\-.]+\.(?:txt|md|json|csv|pdf|docx|xlsx|pptx|py|toml|ya?ml|html|log)\b",
    re.IGNORECASE,
)


def parse_command(text: str) -> Command:
    """Разобрать фразу пользователя в :class:`Command`."""
    raw = (text or "").strip()
    lowered = raw.lower()

    if not raw:
        return Command(raw="", intent=Intent.UNKNOWN)

    if any(word in lowered for word in _WAKE_WORDS):
        return Command(raw=raw, intent=Intent.WAKE)

    if any(word in lowered for word in _SLEEP_WORDS):
        return Command(raw=raw, intent=Intent.SLEEP)

    for prefix in _EDIT_PREFIXES:
        if lowered.startswith(prefix):
            argument = raw[len(prefix) :].strip(" :,")
            return Command(raw=raw, intent=Intent.EDIT_FILE, argument=argument, query=argument)

    for prefix in _FIND_PREFIXES:
        if lowered.startswith(prefix):
            argument = raw[len(prefix) :].strip(" :,")
            return Command(raw=raw, intent=Intent.FIND_FILE, argument=argument, query=argument)

    # Похоже на имя файла — ищем без префикса
    match = _FILENAME.search(raw)
    if match:
        return Command(raw=raw, intent=Intent.FIND_FILE, argument=match.group(0), query=match.group(0))

    return Command(raw=raw, intent=Intent.ASK, argument=raw)


@dataclass(frozen=True, slots=True)
class FileRef:
    """Найденный файл и место, где он нарисован на экране."""

    path: Path
    position: "tuple[float, float]"
    width: float = 0.0
    height: float = 0.0

    @property
    def left(self) -> float:
        return self.position[0]

    @property
    def right(self) -> float:
        return self.position[0] + self.width

    @property
    def center(self) -> tuple[float, float]:
        return (self.position[0] + self.width / 2, self.position[1] + self.height / 2)


__all__ = [
    "Command",
    "CommandRequest",
    "CommandWindow",
    "FileRef",
    "HeadlessCommandWindow",
    "Intent",
    "parse_command",
]
