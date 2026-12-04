"""Состояния и позы персонажа на экране."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum


class AgentState(str, Enum):
    """Что персонаж делает прямо сейчас."""

    IDLE = "idle"
    WALK = "walk"
    TALK = "talk"
    THINK = "think"
    SLEEP = "sleep"
    # Пробуждение — короткая анимация, проигрывается один раз
    WAKE = "wake"
    # Поднятая лапа — жест, проигрывается один раз
    PAW = "paw"

    @property
    def moves(self) -> bool:
        return self is AgentState.WALK

    @property
    def one_shot(self) -> bool:
        """Анимация проигрывается один раз и возвращает в покой."""
        return self in {AgentState.WAKE, AgentState.PAW}


@dataclass(frozen=True, slots=True)
class Point:
    """Точка в координатах экрана (пиксели, начало — левый верхний угол)."""

    x: float = 0.0
    y: float = 0.0

    def distance_to(self, other: "Point") -> float:
        return math.hypot(other.x - self.x, other.y - self.y)

    def moved_towards(self, target: "Point", distance: float) -> "Point":
        remaining = self.distance_to(target)
        if remaining <= distance or remaining == 0.0:
            return target
        ratio = distance / remaining
        return Point(self.x + (target.x - self.x) * ratio, self.y + (target.y - self.y) * ratio)


@dataclass(frozen=True, slots=True)
class Pose:
    """Снимок состояния персонажа для отрисовщика."""

    position: Point = Point()
    facing: int = 1
    state: AgentState = AgentState.IDLE
    # Фаза цикла анимации в диапазоне [0, 1).
    phase: float = 0.0
    # Вертикальное покачивание в пикселях (дыхание/шаг).
    bob: float = 0.0
    # Индекс кадра спрайт-листа.
    frame: int = 0

    def with_state(self, state: AgentState) -> "Pose":
        return Pose(
            position=self.position,
            facing=self.facing,
            state=state,
            phase=self.phase,
            bob=self.bob,
            frame=self.frame,
        )
