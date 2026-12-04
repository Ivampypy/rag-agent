"""Контракт отрисовки персонажа.

Отрисовщик ничего не знает про RAG: он получает кадр (аватар, поза,
текст реплики) и рисует. Реализация появится после видео с движением —
её просто подставят вместо ``HeadlessRenderer``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from .state import Pose


@dataclass(frozen=True, slots=True)
class RenderFrame:
    """Всё, что нужно, чтобы нарисовать персонажа в текущем кадре."""

    avatar: str
    pose: Pose
    image: Path | None = None
    bubble: str | None = None
    # Кадры анимации, если движок их уже сгенерировал (пусто — рисуем image).
    frames: tuple[Path, ...] = ()
    # Какой именно кадр рисовать в этом тике.
    frame_index: int = 0
    # Дополнительные параметры сцены (масштаб, прозрачность, слой).
    extras: dict[str, float] = field(default_factory=dict)


@runtime_checkable
class Renderer(Protocol):
    """Отрисовщик: один кадр — один вызов ``draw``."""

    def draw(self, frame: RenderFrame) -> None: ...

    def close(self) -> None: ...


class HeadlessRenderer:
    """Заглушка: копит кадры, ничего не рисует. Нужна для тестов и симуляций."""

    def __init__(self, *, keep: int = 10) -> None:
        self._frames: list[RenderFrame] = []
        self._keep = max(1, keep)

    @property
    def frames(self) -> list[RenderFrame]:
        return list(self._frames)

    def draw(self, frame: RenderFrame) -> None:
        self._frames.append(frame)
        if len(self._frames) > self._keep:
            self._frames.pop(0)

    def close(self) -> None:
        self._frames.clear()


__all__ = ["HeadlessRenderer", "RenderFrame", "Renderer"]
