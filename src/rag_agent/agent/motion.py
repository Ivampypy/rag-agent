"""Р›РѕРіРёРєР° РґРІРёР¶РµРЅРёСЏ РїРµСЂСЃРѕРЅР°Р¶Р° РїРѕ СЌРєСЂР°РЅСѓ.

Р—РґРµСЃСЊ Р¶РёРІС‘С‚ С‚РѕР»СЊРєРѕ РјР°С‚РµРјР°С‚РёРєР°: РєСѓРґР° РёРґС‚Рё, РєР°Рє Р±С‹СЃС‚СЂРѕ, СЃ РєР°РєРѕР№ С„Р°Р·РѕР№
С€Р°РіР°С‚СЊ. РљР°Рє РёРјРµРЅРЅРѕ СЌС‚Рѕ СЂРёСЃСѓРµС‚СЃСЏ вЂ” РґРµР»Рѕ РѕС‚СЂРёСЃРѕРІС‰РёРєР° (PySide6, QML, РѕРІРµСЂР»РµР№
РїРѕРІРµСЂС… СЂР°Р±РѕС‡РµРіРѕ СЃС‚РѕР»Р°, С‡С‚Рѕ СѓРіРѕРґРЅРѕ). РџРѕСЌС‚РѕРјСѓ РґРІРёР¶РµРЅРёРµ С‚РµСЃС‚РёСЂСѓРµС‚СЃСЏ Р±РµР· GUI.
"""

from __future__ import annotations

import math
from typing import Protocol, runtime_checkable

from ..config import AgentSettings
from .state import AgentState, Point, Pose

_TWO_PI = 2.0 * math.pi

# РЎРѕСЃС‚РѕСЏРЅРёСЏ, РІ РєРѕС‚РѕСЂС‹С… РїРµСЂСЃРѕРЅР°Р¶ СЃС‚РѕРёС‚ РЅР° РјРµСЃС‚Рµ Рё РїСЂРѕСЃС‚Рѕ РїСЂРѕРёРіСЂС‹РІР°РµС‚ Р°РЅРёРјР°С†РёСЋ.
_NON_MOVING = {
    AgentState.TALK,
    AgentState.SLEEP,
    AgentState.WAKE,
    AgentState.PAW,
}


@runtime_checkable
class MotionController(Protocol):
    """РљРѕРЅС‚СЂР°РєС‚ РґРІРёР¶РµРЅРёСЏ: СЃСЋРґР° UI СЃС‚СѓС‡РёС‚СЃСЏ РєР°Р¶РґС‹Р№ РєР°РґСЂ."""

    @property
    def pose(self) -> Pose: ...

    def move_to(self, x: float, y: float) -> None: ...

    def stop(self) -> None: ...

    def set_state(self, state: AgentState) -> None: ...

    def update(self, dt_seconds: float) -> Pose: ...


class LinearMotion:
    """РРґС‘С‚ Рє С†РµР»Рё РїРѕ РїСЂСЏРјРѕР№ СЃ РїРѕСЃС‚РѕСЏРЅРЅРѕР№ СЃРєРѕСЂРѕСЃС‚СЊСЋ.

    * РІ РґРІРёР¶РµРЅРёРё вЂ” СЃРѕСЃС‚РѕСЏРЅРёРµ ``WALK``, С„Р°Р·Р° С€Р°РіР° СЂР°СЃС‚С‘С‚ РїСЂРѕРїРѕСЂС†РёРѕРЅР°Р»СЊРЅРѕ РїСѓС‚Рё;
    * СЃС‚РѕРёС‚ вЂ” ``IDLE`` (РёР»Рё ``TALK``/``SLEEP``, РµСЃР»Рё С‚Р°Рє РїРѕРїСЂРѕСЃРёР»Рё);
    * РїРѕРєР°С‡РёРІР°РЅРёРµ: С€Р°Рі вЂ” Р°РјРїР»РёС‚СѓРґР° 3 px, РїРѕРєРѕР№ вЂ” В«РґС‹С…Р°РЅРёРµВ» 1.5 px.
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
            raise ValueError("СЃРєРѕСЂРѕСЃС‚СЊ РґРѕР»Р¶РЅР° Р±С‹С‚СЊ Р±РѕР»СЊС€Рµ РЅСѓР»СЏ")

        self._position = start or Point(0.0, 0.0)
        self._target = self._position
        self._waypoints: list[Point] = []
        self._facing = 1
        self._state = AgentState.IDLE
        self._phase = 0.0
        self._elapsed = 0.0
        # РЁР°Рі: 2 С„Р°Р·С‹ РЅР° РѕРґРёРЅ В«С€Р°РіВ» вЂ” 60 px РїСѓС‚Рё.
        self._stride_px = 60.0

    # ------------------------------------------------------------------ API
    @property
    def pose(self) -> Pose:
        return self._build_pose()

    @property
    def is_moving(self) -> bool:
        return self._position.distance_to(self._target) > 0.5

    def move_to(self, x: float, y: float) -> None:
        self._waypoints.clear()
        self._target = Point(float(x), float(y))
        if self._state in _NON_MOVING:
            self._state = AgentState.WALK

    def walk_path(self, points: "list[tuple[float, float]] | list[Point]") -> None:
        """РРґС‚Рё РїРѕ Р»РѕРјР°РЅРѕР№: С‚РѕС‡РєРё РѕР±С…РѕРґСЏС‚СЃСЏ РїРѕ РѕС‡РµСЂРµРґРё, Р±РµР· РѕСЃС‚Р°РЅРѕРІРѕРє."""
        waypoints = [
            point if isinstance(point, Point) else Point(float(point[0]), float(point[1]))
            for point in points
        ]
        if not waypoints:
            return

        self._waypoints = waypoints[1:]
        self._target = waypoints[0]
        if self._state in _NON_MOVING:
            self._state = AgentState.WALK

    @property
    def has_waypoints(self) -> bool:
        return bool(self._waypoints)

    def stop(self) -> None:
        self._target = self._position
        self._state = AgentState.IDLE

    def set_state(self, state: AgentState) -> None:
        self._state = state

    def update(self, dt_seconds: float) -> Pose:
        if dt_seconds < 0:
            raise ValueError("dt_seconds РЅРµ РјРѕР¶РµС‚ Р±С‹С‚СЊ РѕС‚СЂРёС†Р°С‚РµР»СЊРЅС‹Рј")
        if dt_seconds == 0:
            return self._build_pose()

        self._elapsed += dt_seconds
        moving_now = False

        if self._state not in _NON_MOVING:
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
                    # РњРµРґР»РµРЅРЅРѕРµ В«РґС‹С…Р°РЅРёРµВ» РІ РїРѕРєРѕРµ.
                    self._phase = (self._phase + dt_seconds * 0.25) % 1.0

            # Р”РѕС€Р»Рё РґРѕ С‚РѕС‡РєРё вЂ” РёРґС‘Рј Рє СЃР»РµРґСѓСЋС‰РµР№, РµСЃР»Рё РїСѓС‚СЊ РЅРµ Р·Р°РєРѕРЅС‡РµРЅ.
            if self._waypoints and self._position.distance_to(self._target) <= 0.5:
                nxt = self._waypoints.pop(0)
                self._target = nxt
                self._state = AgentState.WALK
        else:
            speed = {
                AgentState.TALK: 1.5,
                AgentState.PAW: 1.0,
                AgentState.WAKE: 1.0,
                AgentState.SLEEP: 0.15,
            }.get(self._state, 0.5)
            self._phase = (self._phase + dt_seconds * speed) % 1.0

        self._moving = moving_now
        return self._build_pose()

    # ------------------------------------------------------------ РІРЅСѓС‚СЂРµРЅРЅРѕСЃС‚Рё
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
