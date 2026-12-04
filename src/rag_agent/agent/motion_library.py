"""Библиотека движений: состояние персонажа -> набор кадров.

Связывает :class:`~rag_agent.assets.motion.MotionStore` с состояниями
персонажа. Отрисовщику не нужно знать, откуда взялись кадры: он спрашивает
библиотеку «дай кадры для walk» и получает пути к PNG.

Если для состояния набора нет, возвращается пустой кортеж — отрисовщик
нарисует статичную фотографию.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..assets.motion import MotionClip, MotionError, MotionStore
from .state import AgentState


@dataclass
class MotionLibrary:
    """Наборы движений, разложенные по состояниям."""

    store: MotionStore
    clips: dict[AgentState, MotionClip] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, store: MotionStore) -> "MotionLibrary":
        """Прочитать все наборы и разложить по состояниям.

        Один набор может закрывать несколько состояний; при конфликте
        (два набора на одно состояние) выигрывает тот, что раньше по имени.
        """
        library = cls(store=store)
        for clip in store.list():
            frames = clip.frames
            if not frames:
                library.errors.append(f"{clip.clip_id}: нет кадров")
                continue
            for state_name in clip.states:
                try:
                    state = AgentState(state_name)
                except ValueError:
                    library.errors.append(f"{clip.clip_id}: неизвестное состояние {state_name}")
                    continue
                library.clips.setdefault(state, clip)
        return library

    # ------------------------------------------------------------------ API
    def clip_for(self, state: AgentState) -> MotionClip | None:
        return self.clips.get(state)

    def frames_for(self, state: AgentState) -> tuple[Path, ...]:
        clip = self.clips.get(state)
        return tuple(clip.frames) if clip else ()

    def fps_for(self, state: AgentState) -> float | None:
        clip = self.clips.get(state)
        if clip is None:
            return None
        return clip.fps or 24.0

    @property
    def states(self) -> tuple[AgentState, ...]:
        return tuple(sorted(self.clips, key=lambda item: item.value))

    def describe(self) -> list[str]:
        lines: list[str] = []
        for state in self.states:
            clip = self.clips[state]
            fps = f"{clip.fps:.0f} fps" if clip.fps else "fps неизвестен"
            lines.append(f"{state.value:<6} -> {clip.clip_id} ({clip.frame_count} кадров, {fps})")
        return lines


def frame_at(frames: tuple[Path, ...], phase: float) -> tuple[Path | None, int]:
    """Выбрать кадр по фазе [0, 1). Возвращает (путь, индекс)."""
    if not frames:
        return None, 0
    index = int(phase * len(frames)) % len(frames)
    return frames[index], index


__all__ = ["MotionLibrary", "MotionError", "frame_at"]
