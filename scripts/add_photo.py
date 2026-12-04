#!/usr/bin/env python
"""CLI: добавить фотографию пользователя для «оживления» персонажа.

Примеры:

    python scripts/add_photo.py C:\\Users\\user\\Pictures\\me.jpg
    python scripts/add_photo.py dog.png --kind dog --name rex
    python scripts/add_photo.py --list
    python scripts/add_photo.py --show rex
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

from rag_agent.assets import PhotoError, PhotoStore  # noqa: E402
from rag_agent.config import load_settings  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Фотографии пользователя для анимации персонажа."
    )
    parser.add_argument("image", nargs="?", type=Path, help="файл (png/jpg/webp)")
    parser.add_argument("--name", default=None, help="имя (по умолчанию — имя файла)")
    parser.add_argument(
        "--kind",
        default="person",
        choices=["person", "dog", "cat", "robot", "other"],
        help="что на фотографии",
    )
    parser.add_argument("--overwrite", action="store_true", help="заменить существующую")
    parser.add_argument("--list", action="store_true", help="показать все фотографии")
    parser.add_argument("--show", default=None, metavar="ID", help="подробности по одной")
    parser.add_argument("--remove", default=None, metavar="ID", help="удалить фотографию")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings().ensure_dirs()
    store = PhotoStore(
        settings.paths.photos,
        max_bytes=settings.photos.max_photo_bytes,
        formats=settings.photos.formats,
    )

    # --- удаление -------------------------------------------------------
    if args.remove:
        try:
            store.remove(args.remove)
        except PhotoError as exc:
            print(f"Ошибка: {exc}")
            return 1
        print(f"Удалено: {args.remove}")
        return 0

    # --- подробности ----------------------------------------------------
    if args.show:
        try:
            photo = store.get(args.show)
        except PhotoError as exc:
            print(f"Ошибка: {exc}")
            return 1
        print(f"Фотография : {photo.photo_id}")
        print(f"Тип        : {photo.kind}")
        print(f"Формат     : {photo.format} {photo.width}x{photo.height}")
        print(f"Размер     : {photo.metadata.get('size_bytes', 0) / 1024:.1f} КБ")
        print(f"Исходник   : {photo.original}")
        print(f"Кадры      : {photo.frames_dir} ({len(photo.frame_files())} шт.)")
        print(f"Анимация   : {photo.animation.get('status')}")
        return 0

    # --- список ---------------------------------------------------------
    if args.list or args.image is None:
        photos = store.list()
        if not photos:
            print(f"Фотографий нет. Каталог: {settings.paths.photos}")
            print("Добавить: python scripts/add_photo.py <файл> --kind person")
            return 0
        header = f"{'id':<20} {'тип':<7} {'размер':<12} {'анимация':<10} файл"
        print(header)
        print("-" * len(header))
        for photo in photos:
            dimensions = (
                f"{photo.width}x{photo.height}" if photo.width and photo.height else "?"
            )
            print(
                f"{photo.photo_id:<20} {photo.kind:<7} {dimensions:<12} "
                f"{photo.animation.get('status', '-'):<10} {photo.original.name}"
            )
        return 0

    # --- импорт ---------------------------------------------------------
    try:
        photo = store.import_photo(
            args.image,
            name=args.name,
            kind=args.kind,
            overwrite=args.overwrite,
        )
    except PhotoError as exc:
        print(f"Ошибка: {exc}")
        return 1

    print(f"Фотография добавлена: {photo.photo_id} ({photo.kind})")
    print(f"  исходник : {photo.original}")
    print(f"  размеры  : {photo.width}x{photo.height}")
    print(f"  кадры    : {photo.frames_dir} (пока пусто — ждёт движок анимации)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
