"""Персонаж на экране: движение + отрисовка + реплики.

Связка тонкая: ``tick`` двигает персонажа, собирает кадр и отдаёт его
отрисовщику. Вся платформенная специфика (окно, прозрачность, поверх
других окон) — за пределами этого модуля.
"""

from __future__ import annotations

from pathlib import Path

from ..config import AgentSettings, Settings
from ..utils.paths import ensure_dir
from .motion import LinearMotion, MotionController
from .renderer import HeadlessRenderer, RenderFrame, Renderer
from .state import AgentState, Point, Pose


class AgentPresence:
    """Публичный фасад присутствия агента на экране."""

    def __init__(
        self,
        settings: Settings,
        *,
        motion: MotionController | None = None,
        renderer: Renderer | None = None,
    ) -> None:
        self.settings = settings
        self.motion = motion or LinearMotion(settings.agent)
        self.renderer = renderer or HeadlessRenderer()
        self._bubble: str | None = None
        self._bubble_until: float = 0.0
        self._clock: float = 0.0
        self._avatar: str = settings.agent.default_avatar
        self._photo_id: str | None = None
        self._frames: tuple[Path, ...] = ()
        self._image = self._resolve_avatar_image(self._avatar)

    # ------------------------------------------------------------------ API
    @property
    def pose(self) -> Pose:
        return self.motion.pose

    @property
    def avatar(self) -> str:
        return self._avatar

    def set_avatar(self, name: str, image: "object | None" = None) -> None:
        """Переключить аватар на пользовательскую картинку."""
        self._avatar = name
        self._image = image if image is not None else self._resolve_avatar_image(name)

    def set_photo(self, photo_id: str) -> None:
        """Взять за основу фотографию пользователя (человек, собака, кто угодно).

        Кадры анимации читаются один раз и кэшируются: если движок допишет
        новые, вызови :meth:`reload_frames`.
        """
        from ..assets import PhotoError, PhotoStore

        try:
            photo = self._photo_store().get(photo_id)
        except PhotoError as exc:
            raise ValueError(f"Фотография '{photo_id}' недоступна: {exc}") from exc

        self._avatar = photo.photo_id
        self._image = photo.original
        self._photo_id = photo.photo_id
        self._frames = tuple(photo.frame_files())

    def reload_frames(self) -> tuple[Path, ...]:
        """Перечитать кадры анимации после работы движка."""
        if self._photo_id is None:
            return ()
        try:
            photo = self._photo_store().get(self._photo_id)
        except Exception:  # noqa: BLE001 - фото могли удалить
            self._frames = ()
            return ()
        self._frames = tuple(photo.frame_files())
        return self._frames

    def photo_frames(self) -> tuple[Path, ...]:
        """Кадры анимации текущей фотографии (пусто, пока их нет)."""
        return self._frames

    def _photo_store(self):
        from ..assets import PhotoStore

        return PhotoStore(
            self.settings.paths.photos,
            max_bytes=self.settings.photos.max_photo_bytes,
            formats=self.settings.photos.formats,
        )

    def move_to(self, x: float, y: float) -> None:
        self.motion.move_to(x, y)

    def say(self, text: str, *, seconds: float = 5.0) -> None:
        self._bubble = text
        self._bubble_until = self._clock + seconds
        self.motion.set_state(AgentState.TALK)

    def sleep(self) -> None:
        self._bubble = None
        self.motion.set_state(AgentState.SLEEP)

    def wake(self) -> None:
        self.motion.set_state(AgentState.IDLE)

    def tick(self, dt_seconds: float) -> RenderFrame:
        self._clock += dt_seconds
        pose = self.motion.update(dt_seconds)

        if self._bubble and self._clock >= self._bubble_until:
            self._bubble = None
            if pose.state is AgentState.TALK:
                self.motion.set_state(AgentState.IDLE)
                pose = self.motion.update(0.0)

        frame = RenderFrame(
            avatar=self._avatar,
            pose=pose,
            image=self._image,
            bubble=self._bubble,
            frames=self._frames,
        )
        self.renderer.draw(frame)
        return frame

    def close(self) -> None:
        self.renderer.close()

    # ------------------------------------------------------------ внутренности
    def _resolve_avatar_image(self, name: str):
        try:
            from ..assets import AvatarStore

            store = AvatarStore(
                self.settings.paths.avatars,
                max_bytes=self.settings.assets.max_avatar_bytes,
                formats=self.settings.assets.formats,
            )
            return store.get(name).image
        except Exception:  # noqa: BLE001 - нет аватара = рисуем заглушку
            ensure_dir(self.settings.paths.avatars)
            return None


__all__ = ["AgentPresence"]
