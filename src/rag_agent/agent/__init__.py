"""Агент: движение по экрану, отрисовка и реплики."""

from __future__ import annotations

from .commands import (
    Command,
    CommandRequest,
    CommandWindow,
    FileRef,
    HeadlessCommandWindow,
    Intent,
    parse_command,
)
from .desktop import CommandResult, DesktopAgent, FileLocator, SimpleFileLocator
from .motion import LinearMotion, MotionController
from .motion_library import MotionLibrary, frame_at
from .presence import AgentPresence
from .renderer import HeadlessRenderer, RenderFrame, Renderer
from .state import AgentState, Point, Pose

__all__ = [
    "AgentPresence",
    "AgentState",
    "Command",
    "CommandRequest",
    "CommandResult",
    "CommandWindow",
    "DesktopAgent",
    "FileLocator",
    "FileRef",
    "HeadlessCommandWindow",
    "HeadlessRenderer",
    "Intent",
    "LinearMotion",
    "MotionController",
    "MotionLibrary",
    "Point",
    "Pose",
    "RenderFrame",
    "Renderer",
    "SimpleFileLocator",
    "frame_at",
    "parse_command",
]
