"""Логика движения персонажа по экрану.

Здесь живёт только математика: куда идти, как быстро, с какой фазой
шагать. Как именно это рисуется — дело отрисовщика (PySide6, QML, оверлей
поверх рабочего стола, что угодно). Поэтому движение тестируется без GUI.
"""

from __future__ import annotations

import math
from typing import Protocol, runtime_checkable

from ..config import AgentSettings
from .state import AgentState, Point, Pose

_TWO_PI = 2.0 * math.pi


@runtime_checkable
class MotionController(Protocol):
    """Контракт движения: сюда UI стучится каждый кадр."""

    @property
    def pose(self) -> Pose: ...

    def move_to(self, x: float, y: float) -> None: ...

    def stop(self) -> None: ...

    def set_state(self, state: AgentState) -> None: ...

    def update(self, dt_seconds: float) -> Pose: ...


class LinearMotion:
    """Идёт к цели по прямой с постоянной скоростью.

    * в движении — состояние ``WALK``, фаза шага растёт пропорционально пути;
    * стоит — ``IDLE`` (или ``TALK``/``SLEEP``, если так попросили);
    * покачивание: шаг — амплитуда 3 px, покой — «дыхание» 1.5 px.
    """

    def __init__(
        self,
        settings: AgentSettings | None = None,
        *,
        start: Point | None = None,
        speed_px_per_second: float | None = None,
    ) -> None:
        config = settings or AgentSettings()
        self._speed = (
            speed_px_per_second
            if speed_px_per_second is not None
            else config.walk_speed_px_per_second
        )
        if self._speed <= 0:
            raise ValueError("скорость должна быть больше нуля")

        self._position = start or Point(0.0, 0.0)
        self._target = self._position
        self._facing = 1
        self._state = AgentState.IDLE
        self._phase = 0.0
        self._elapsed = 0.0
        # Шаг: 2 фазы на один «шаг» — 60 px пути.
        self._stride_px = 60.0

    # ------------------------------------------------------------------ API
    @property
    def pose(self) -> Pose:
        return self._build_pose()

    @property
    def is_moving(self) -> bool:
        return self._position.distance_to(self._target) > 0.5

    def move_to(self, x: float, y: float) -> None:
        self._target = Point(float(x), float(y))
        if self._state in {AgentState.TALK, AgentState.SLEEP}:
            self._state = AgentState.WALK

    def stop(self) -> None:
        self._target = self._position
        self._state = AgentState.IDLE

    def set_state(self, state: AgentState) -> None:
        self._state = state

    def update(self, dt_seconds: float) -> Pose:
        if dt_seconds < 0:
            raise ValueError("dt_seconds не может быть отрицательным")
        if dt_seconds == 0:
            return self._build_pose()

        self._elapsed += dt_seconds
        moving_now = False

        if self._state not in {AgentState.TALK, AgentState.SLEEP}:
            remaining = self._position.distance_to(self._target)
            if remaining > 0.5:
                step = min(self._speed * dt_seconds, remaining)
                previous = self._position
                self._position = self._position.moved_towards(self._target, step)
                self._facing = 1 if self._position.x >= previous.x else -1
                self._phase = (self._phase + step / self._stride_px) % 1.0
                moving_now = True
                if self._position.distance_to(self._target) <= 0.5:
                    self._position = self._target
                    self._state = AgentState.IDLE
                else:
                    self._state = AgentState.WALK
            else:
                self._position = self._target
                self._state = AgentState.IDLE if self._state is AgentState.WALK else self._state
                if self._state is AgentState.IDLE:
                    # Медленное «дыхание» в покое.
                    self._phase = (self._phase + dt_seconds * 0.25) % 1.0
        else:
            if self._state is AgentState.TALK:
                self._phase = (self._phase + dt_seconds * 1.5) % 1.0

        self._moving = moving_now
        return self._build_pose()

    # ------------------------------------------------------------ внутренности
    def _build_pose(self) -> Pose:
        if self._state is AgentState.WALK:
            bob = math.sin(self._phase * _TWO_PI) * 3.0
            frame = int(self._phase * 4) % 4
        elif self._state is AgentState.TALK:
            bob = math.sin(self._phase * _TWO_PI) * 1.0
            frame = 0
        elif self._state is AgentState.SLEEP:
            bob = 0.0
            frame = 0
        else:
            bob = math.sin(self._phase * _TWO_PI) * 1.5
            frame = 0

        return Pose(
            position=self._position,
            facing=self._facing,
            state=self._state,
            phase=self._phase,
            bob=bob,
            frame=frame,
        )


__all__ = ["LinearMotion", "MotionController"]
