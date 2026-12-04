#!/usr/bin/env python
"""CLI: положить анимацию движения в проект.

Куда класть файлы:

    data/assets/motion/_inbox/        <- видеофайлы и папки с кадрами
    или просто любая папка на диске, путь к которой вы укажете

Примеры:

    python scripts/add_motion.py --where
    python scripts/add_motion.py --import-inbox
    python scripts/add_motion.py C:\\Users\\user\\Videos\\walk.mp4 --name walk
    python scripts/add_motion.py .\\inbox\\idle_frames --name idle --fps 24 --states idle
    python scripts/add_motion.py --list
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

from rag_agent.assets.motion import KNOWN_STATES, MotionError, MotionStore  # noqa: E402
from rag_agent.config import load_settings  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Наборы анимации движения персонажа."
    )
    parser.add_argument("source", nargs="?", type=Path, help="видеофайл или папка с кадрами")
    parser.add_argument("--name", default=None, help="имя набора (например walk, idle)")
    parser.add_argument("--fps", type=float, default=24.0, help="частота кадров (для папки кадров)")
    parser.add_argument(
        "--states",
        nargs="+",
        default=["walk"],
        choices=list(KNOWN_STATES),
        help="к какому состоянию персонажа относится набор",
    )
    parser.add_argument("--no-loop", action="store_true", help="анимация не зацикливается")
    parser.add_argument("--overwrite", action="store_true", help="заменить существующий набор")
    parser.add_argument("--list", action="store_true", help="показать наборы")
    parser.add_argument("--where", action="store_true", help="показать папку для файлов")
    parser.add_argument("--import-inbox", action="store_true", help="забрать всё из _inbox")
    parser.add_argument("--remove", default=None, metavar="ID", help="удалить набор")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings().ensure_dirs()
    store = MotionStore(
        settings.paths.motion,
        max_bytes=settings.motion.max_motion_bytes,
        video_formats=settings.motion.video_formats,
        frame_formats=settings.motion.frame_formats,
    )

    # --- куда класть ----------------------------------------------------
    if args.where:
        print("Папка для файлов:")
        print(f"  {store.inbox()}")
        print()
        print("Можно положить туда:")
        print(f"  · видеофайл ({', '.join(settings.motion.video_formats)})")
        print(f"  · папку с кадрами ({', '.join(settings.motion.frame_formats)})")
        print()
        print("Потом: python scripts/add_motion.py --import-inbox")
        return 0

    # --- удаление -------------------------------------------------------
    if args.remove:
        try:
            store.remove(args.remove)
        except MotionError as exc:
            print(f"Ошибка: {exc}")
            return 1
        print(f"Удалено: {args.remove}")
        return 0

    # --- список ---------------------------------------------------------
    if args.list:
        clips = store.list()
        if not clips:
            print(f"Наборов нет. Папка для файлов: {store.inbox()}")
            return 0
        header = f"{'id':<20} {'тип':<7} {'кадров':>7} {'fps':>6} {'размер':<12} состояния"
        print(header)
        print("-" * len(header))
        for clip in clips:
            size = f"{clip.width}x{clip.height}" if clip.width and clip.height else "—"
            fps = f"{clip.fps:.0f}" if clip.fps else "—"
            print(
                f"{clip.clip_id:<20} {clip.kind:<7} {clip.frame_count:>7} "
                f"{fps:>6} {size:<12} {', '.join(clip.states)}"
            )
        return 0

    # --- импорт всей папки ---------------------------------------------
    if args.import_inbox:
        items = store.inbox_files()
        if not items:
            print(f"В папке пусто: {store.inbox()}")
            return 0
        failures = 0
        for item in items:
            try:
                if item.is_dir():
                    clip = store.import_frames(
                        item,
                        fps=args.fps,
                        loop=not args.no_loop,
                        states=args.states,
                        overwrite=args.overwrite,
                    )
                else:
                    clip = store.import_video(
                        item,
                        loop=not args.no_loop,
                        states=args.states,
                        overwrite=args.overwrite,
                    )
            except MotionError as exc:
                print(f"  ! {item.name}: {exc}")
                failures += 1
                continue
            print(f"  + {clip.clip_id}: {clip.kind}, кадров {clip.frame_count}")
        print()
        print(f"Готово. Ошибок: {failures}")
        return 0 if failures == 0 else 1

    # --- импорт одного источника ---------------------------------------
    if args.source is None:
        print("Укажи видеофайл или папку с кадрами. Справка: --where")
        return 1

    try:
        if args.source.is_dir():
            clip = store.import_frames(
                args.source,
                name=args.name,
                fps=args.fps,
                loop=not args.no_loop,
                states=args.states,
                overwrite=args.overwrite,
            )
        else:
            clip = store.import_video(
                args.source,
                name=args.name,
                loop=not args.no_loop,
                states=args.states,
                overwrite=args.overwrite,
            )
    except MotionError as exc:
        print(f"Ошибка: {exc}")
        return 1

    print(f"Набор добавлен: {clip.clip_id} ({clip.kind})")
    print(f"  каталог  : {clip.directory}")
    print(f"  кадров   : {clip.frame_count}" + (f", {clip.fps:.0f} fps" if clip.fps else ""))
    print(f"  состояния: {', '.join(clip.states)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
