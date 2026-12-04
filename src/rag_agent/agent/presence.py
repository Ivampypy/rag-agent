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
from .motion_library import MotionLibrary, frame_at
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
        self._library: MotionLibrary | None = None
        self._one_shot: AgentState | None = None
        self._one_shot_elapsed = 0.0
        self._one_shot_then = AgentState.IDLE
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

    def load_motions(self) -> MotionLibrary:
        """Подхватить наборы движения из data/assets/motion."""
        from ..assets.motion import MotionStore

        store = MotionStore(
            self.settings.paths.motion,
            max_bytes=self.settings.motion.max_motion_bytes,
            video_formats=self.settings.motion.video_formats,
            frame_formats=self.settings.motion.frame_formats,
        )
        self._library = MotionLibrary.load(store)
        return self._library

    @property
    def motions(self) -> MotionLibrary | None:
        return self._library

    def _frames_for(self, pose: Pose) -> tuple[tuple[Path, ...], int]:
        """Кадры для текущего состояния: сначала движения, потом фотография."""
        if self._library is not None:
            clip_frames = self._library.frames_for(pose.state)
            if clip_frames:
                if self._one_shot is not None:
                    fps = self._library.fps_for(pose.state) or 24.0
                    index = min(int(self._one_shot_elapsed * fps), len(clip_frames) - 1)
                    return clip_frames, index
                path, index = frame_at(clip_frames, pose.phase)
                return clip_frames, index
        if self._frames:
            path, index = frame_at(self._frames, pose.phase)
            return self._frames, index
        return (), 0

    # ----------------------------------------------------- одноразовые анимации
    def play_once(self, state: AgentState, *, then: AgentState = AgentState.IDLE) -> None:
        """Проиграть анимацию один раз (пробуждение, поднятая лапа)."""
        self._one_shot = state
        self._one_shot_then = then
        self._one_shot_elapsed = 0.0
        self.motion.set_state(state)

    @property
    def one_shot(self) -> AgentState | None:
        return self._one_shot

    def _one_shot_duration(self) -> float:
        if self._one_shot is None or self._library is None:
            return 1.0
        clip = self._library.clip_for(self._one_shot)
        if clip is None:
            return 1.0
        fps = clip.fps or 24.0
        return max(0.1, clip.frame_count / fps)

    def move_to(self, x: float, y: float) -> None:
        self.motion.move_to(x, y)

    def say(self, text: str, *, seconds: float = 5.0) -> None:
        """Показать реплику. Не прерывает одноразовые анимации и сон."""
        self._bubble = text
        self._bubble_until = self._clock + seconds
        state = self.motion.pose.state
        if self._one_shot is None and state not in {AgentState.SLEEP, AgentState.WALK}:
            self.motion.set_state(AgentState.TALK)

    def sleep(self) -> None:
        self._bubble = None
        self.motion.set_state(AgentState.SLEEP)

    def wake(self) -> None:
        self.motion.set_state(AgentState.IDLE)

    def tick(self, dt_seconds: float) -> RenderFrame:
        self._clock += dt_seconds

        # Одноразовая анимация: докручиваем фазу и возвращаем в покой.
        if self._one_shot is not None:
            self._one_shot_elapsed += dt_seconds
            if self._one_shot_elapsed >= self._one_shot_duration():
                self._one_shot = None
                self.motion.set_state(self._one_shot_then)

        pose = self.motion.update(dt_seconds)

        if self._bubble and self._clock >= self._bubble_until:
            self._bubble = None
            if pose.state is AgentState.TALK:
                self.motion.set_state(AgentState.IDLE)
                pose = self.motion.update(0.0)

        frames, frame_index = self._frames_for(pose)

        frame = RenderFrame(
            avatar=self._avatar,
            pose=pose,
            image=self._image,
            bubble=self._bubble,
            frames=frames,
            frame_index=frame_index,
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
