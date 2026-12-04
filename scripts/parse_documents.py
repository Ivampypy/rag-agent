#!/usr/bin/env python
"""CLI: разобрать документы пользователя и подготовить текст к чанкингу.

Примеры:

    python scripts/parse_documents.py
    python scripts/parse_documents.py --raw D:/Docs --out data/processed/docs.jsonl
    python scripts/parse_documents.py --limit 5
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# Консоль Windows по умолчанию отдаёт cp866/cp1251 — принудительно печатаем UTF-8,
# чтобы русский текст не превращался в кракозябры при перенаправлении вывода.
if sys.platform == "win32":
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")

from rag_agent.config import load_settings  # noqa: E402
from rag_agent.ingestion.loader import DocumentLoader  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Парсинг документов из data/raw и подготовка текста к нарезке на чанки."
    )
    parser.add_argument("--config", type=Path, default=None, help="путь к settings.toml")
    parser.add_argument("--raw", type=Path, default=None, help="каталог с документами (по умолчанию из конфига)")
    parser.add_argument("--out", type=Path, default=None, help="куда писать JSONL (по умолчанию из конфига)")
    parser.add_argument("--limit", type=int, default=None, help="обработать только N файлов")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings(args.config).ensure_dirs()
    loader = DocumentLoader(settings, raw_dir=args.raw)

    print(f"Источник : {loader.raw_dir}")
    print(f"Форматы  : {', '.join(sorted(settings.ingestion.allowed_suffixes))}")

    started = time.perf_counter()
    documents, errors = loader.load_all()
    if args.limit is not None:
        documents = documents[: args.limit]
    elapsed = time.perf_counter() - started

    if documents:
        target = loader.export_jsonl(documents, args.out)
        print(f"Результат: {target}")
    else:
        target = None
        print("Результат: документов не найдено — положи файлы в data/raw")

    print()
    header = f"{'файл':<50} {'формат':<8} {'символов':>10} {'слов':>8}"
    print(header)
    print("-" * len(header))
    for document in documents:
        name = document.relative_source
        if len(name) > 48:
            name = "..." + name[-45:]
        print(f"{name:<50} {document.metadata.get('suffix', ''):<8} {document.chars:>10} {document.words:>8}")

    if documents:
        total_chars = sum(document.chars for document in documents)
        total_words = sum(document.words for document in documents)
        print("-" * len(header))
        print(f"Итого: {len(documents)} документ(ов), {total_chars} символов, {total_words} слов, {elapsed:.2f} с")

    if errors:
        print()
        print(f"Пропущено с ошибками: {len(errors)}")
        for path, message in errors:
            print(f"  ! {message}")

    return 0 if documents and not errors else (0 if documents else 1)


if __name__ == "__main__":
    raise SystemExit(main())
