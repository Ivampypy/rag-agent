#!/usr/bin/env python
"""ASCII-прокрутка: как именно пёс идёт по экрану.

Печатает кадр за кадром: время, состояние, координаты, номер кадра GIF
и схематичную карту экрана, где видно положение пса и куда он идёт.

    python scripts/preview_walk.py
    python scripts/preview_walk.py --seconds 3 --from 100,600 --to 1200,600
    python scripts/preview_walk.py --scenario find        # с остановкой и лапой
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if sys.platform == "win32":
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")

from rag_agent.agent import AgentPresence, AgentState  # noqa: E402
from rag_agent.config import load_settings  # noqa: E402

MAP_WIDTH = 56
MAP_HEIGHT = 9
SCREEN = (1536.0, 864.0)


def render_map(position: tuple[float, float], target: tuple[float, float] | None, facing: int) -> list[str]:
    """Нарисовать схему экрана с псом и целью."""
    columns = MAP_WIDTH
    rows = MAP_HEIGHT

    def to_cell(x: float, y: float) -> tuple[int, int]:
        column = int(max(0.0, min(x / SCREEN[0], 1.0)) * (columns - 1))
        row = int(max(0.0, min(y / SCREEN[1], 1.0)) * (rows - 1))
        return column, row

    grid = [[" "] * columns for _ in range(rows)]
    for row in range(rows):
        for column in range(columns):
            if row == 0 or row == rows - 1:
                grid[row][column] = "─"
        grid[row][0] = "│"
        grid[row][columns - 1] = "│"

    if target is not None:
        column, row = to_cell(*target)
        if 0 < row < rows - 1:
            grid[row][column] = "✖"

    column, row = to_cell(*position)
    symbol = "▶" if facing >= 0 else "◀"
    grid[row][column] = symbol
    return ["".join(line) for line in grid]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ASCII-прогон ходьбы пса.")
    parser.add_argument("--seconds", type=float, default=2.5, help="длительность прогона")
    parser.add_argument("--dt", type=float, default=0.1, help="шаг симуляции")
    parser.add_argument("--from", dest="start", default="100,600", help="стартовая точка x,y")
    parser.add_argument("--to", dest="end", default="1200,600", help="цель x,y")
    parser.add_argument("--scenario", choices=["walk", "find"], default="find",
                        help="walk — только идёт, find — идёт и поднимает лапу")
    parser.add_argument("--every", type=float, default=0.3, help="как часто печатать кадр")
    args = parser.parse_args(argv)

    settings = load_settings()
    presence = AgentPresence(settings)
    library = presence.load_motions()

    start = tuple(float(value) for value in args.start.split(","))
    end = tuple(float(value) for value in args.end.split(","))

    presence.motion._position = type(presence.pose.position)(start[0], start[1])  # noqa: SLF001
    presence.motion.move_to(*end)

    walk_frames = len(library.frames_for(AgentState.WALK))
    print(f"Экран {SCREEN[0]:.0f}x{SCREEN[1]:.0f}, скорость {settings.agent.walk_speed_px_per_second:.0f} px/с")
    print(f"Кадров в наборе walk: {walk_frames}, цель: ({end[0]:.0f}, {end[1]:.0f})")
    print()

    elapsed = 0.0
    next_print = 0.0
    paw_shown = False

    while elapsed <= args.seconds:
        frame = presence.tick(args.dt)
        elapsed += args.dt

        if elapsed >= next_print:
            next_print += args.every
            pose = frame.pose
            name = frame.frames[frame.frame_index].name if frame.frames else "—"
            distance = ((pose.position.x - end[0]) ** 2 + (pose.position.y - end[1]) ** 2) ** 0.5
            print(
                f"t={elapsed:4.1f}с  {pose.state.value:<5} x={pose.position.x:7.1f} y={pose.position.y:6.1f}  "
                f"кадр {frame.frame_index:>2}/{len(frame.frames):<2} {name}  до цели {distance:6.0f} px"
            )
            for line in render_map((pose.position.x, pose.position.y), end, pose.facing):
                print(f"        {line}")
            print()

        if args.scenario == "find" and not paw_shown and presence.motion.is_moving is False:
            presence.play_once(AgentState.PAW, then=AgentState.IDLE)
            paw_shown = True
            print("        ── дошёл, поднимает лапу ──\n")

    if not paw_shown:
        presence.play_once(AgentState.PAW, then=AgentState.IDLE)
        print("        ── дошёл, поднимает лапу ──")
        for _ in range(6):
            frame = presence.tick(0.05)
            print(f"        лапа: кадр {frame.frame_index}/{len(frame.frames)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
