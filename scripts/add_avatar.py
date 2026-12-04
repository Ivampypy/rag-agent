#!/usr/bin/env python
"""CLI: добавить свою картинку в качестве аватара агента.

Примеры:

    python scripts/add_avatar.py C:\\Users\\user\\Pictures\\my-dog.png --kind dog
    python scripts/add_avatar.py photo.jpg --name me --kind person
    python scripts/add_avatar.py --list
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

from rag_agent.assets import AvatarError, AvatarStore  # noqa: E402
from rag_agent.config import load_settings  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Управление аватарами персонажа.")
    parser.add_argument("image", nargs="?", type=Path, help="картинка (png/jpg/webp)")
    parser.add_argument("--name", default=None, help="имя аватара (по умолчанию — имя файла)")
    parser.add_argument(
        "--kind",
        default="other",
        choices=["person", "dog", "cat", "robot", "other"],
        help="что на картинке",
    )
    parser.add_argument("--overwrite", action="store_true", help="заменить существующий аватар")
    parser.add_argument("--list", action="store_true", help="показать все аватары")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings().ensure_dirs()
    store = AvatarStore(
        settings.paths.avatars,
        max_bytes=settings.assets.max_avatar_bytes,
        formats=settings.assets.formats,
    )

    if args.list or args.image is None:
        avatars = store.list()
        if not avatars:
            print(f"Аватаров нет. Каталог: {settings.paths.avatars}")
            return 0
        print(f"Аватары в {settings.paths.avatars}:")
        for avatar in avatars:
            print(f"  {avatar.name:<20} {avatar.kind:<7} {avatar.image.name}")
        return 0

    try:
        avatar = store.import_image(
            args.image,
            name=args.name,
            kind=args.kind,
            overwrite=args.overwrite,
        )
    except AvatarError as exc:
        print(f"Ошибка: {exc}")
        return 1

    print(f"Аватар добавлен: {avatar.name} ({avatar.kind})")
    print(f"  файл: {avatar.image}")
    print(f"  размер: {avatar.metadata['size_bytes'] / 1024:.1f} КБ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
