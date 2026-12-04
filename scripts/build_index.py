#!/usr/bin/env python
"""CLI: собрать векторный индекс в ChromaDB из data/processed/documents.jsonl.

Примеры:

    python scripts/build_index.py
    python scripts/build_index.py --rebuild
    python scripts/build_index.py --limit 3 --batch-size 8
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

from rag_agent.config import load_settings  # noqa: E402
from rag_agent.indexing import IndexBuilder, IndexingError  # noqa: E402
from rag_agent.vectorstore import VectorStoreError  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Сборка векторного индекса: чанки -> эмбеддинги -> ChromaDB."
    )
    parser.add_argument("--config", type=Path, default=None, help="путь к settings.toml")
    parser.add_argument("--rebuild", action="store_true", help="очистить коллекцию перед сборкой")
    parser.add_argument("--limit", type=int, default=None, help="обработать только N документов")
    parser.add_argument("--batch-size", type=int, default=None, help="размер батча эмбеддингов")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings(args.config).ensure_dirs()

    print(f"Модель эмбеддингов : {settings.embeddings.provider} / {settings.embeddings.model}")
    print(f"Хранилище          : {settings.vectorstore.provider} -> {settings.paths.chroma}")
    print(f"Коллекция          : {settings.vectorstore.collection}")
    print()

    builder = IndexBuilder(settings, progress=lambda message: print(f"  · {message}"))
    try:
        stats = builder.build(
            rebuild=args.rebuild,
            limit=args.limit,
            batch_size=args.batch_size,
        )
    except (IndexingError, VectorStoreError) as exc:
        print(f"Ошибка: {exc}")
        return 1
    finally:
        builder.close()

    print()
    print("Готово:")
    print(f"  документов : {stats.documents}")
    print(f"  чанков     : {stats.chunks}")
    print(f"  векторов   : {stats.vectors}")
    print(f"  время      : {stats.seconds:.2f} с")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
