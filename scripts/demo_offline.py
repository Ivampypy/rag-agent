#!/usr/bin/env python
"""Демо полного RAG-пайплайна без chromadb и без скачанных эмбеддингов.

Показывает весь путь целиком на этой машине:

    документы -> парсинг -> чанки -> эмбеддинги -> поиск -> локальная модель -> ответ

Вместо ChromaDB — хранилище в памяти, вместо bge-m3 — детерминированные
hash-эмбеддинги (качество поиска ниже, зато работает офлайн и без установки).
LLM — qwen2.5 через Ollama, она уже скачана.

Примеры:

    python scripts/demo_offline.py
    python scripts/demo_offline.py --question "какие лицензии у моделей?"
    python scripts/demo_offline.py --corpus docs --top-k 3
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

if sys.platform == "win32":
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")

from rag_agent.config import load_settings  # noqa: E402
from rag_agent.embeddings import HashEmbedder  # noqa: E402
from rag_agent.indexing import IndexBuilder, Retriever  # noqa: E402
from rag_agent.ingestion import DocumentLoader  # noqa: E402
from rag_agent.llm import build_llm  # noqa: E402
from rag_agent.rag import RagAgent  # noqa: E402
from rag_agent.vectorstore import MemoryVectorStore  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Демо RAG без внешних сервисов.")
    parser.add_argument("--question", default="какие лицензии у моделей и что можно коммерчески?")
    parser.add_argument("--corpus", default=None, help="каталог с документами (по умолчанию docs/ и README)")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--no-llm", action="store_true", help="только поиск, без обращения к модели")
    return parser


def collect_corpus(settings, corpus: str | None) -> list:
    """Разобрать документы для демо."""
    loader = DocumentLoader(settings, raw_dir=corpus or settings.paths.docs)
    documents, errors = loader.load_all()

    # README.md лежит в корне, а не в docs/ — добавим отдельно
    readme = settings.paths.root / "README.md"
    if corpus is None and readme.exists():
        try:
            documents.append(loader.load_file(readme))
        except Exception:  # noqa: BLE001
            pass

    if errors:
        print(f"Пропущено файлов: {len(errors)}")
    return documents


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings().ensure_dirs()

    print("=== 1. Документы ===")
    documents = collect_corpus(settings, args.corpus)
    if not documents:
        print("Нечего разбирать: положи документы в data/raw или укажи --corpus")
        return 1
    for document in documents:
        print(f"  {document.relative_source:<45} {document.chars:>7} символов")

    print("\n=== 2. Чанки и поиск ===")
    embedder = HashEmbedder(256)
    store = MemoryVectorStore("demo")
    stats = IndexBuilder(settings, embedder=embedder, store=store).build(
        [document.to_record() for document in documents]
    )
    print(f"  чанков: {stats.chunks}, векторов: {stats.vectors}")

    retriever = Retriever(settings, embedder=embedder, store=store)
    started = time.perf_counter()
    hits = retriever.search(args.question, top_k=args.top_k)
    print(f"  поиск занял {(time.perf_counter() - started) * 1000:.0f} мс")
    for index, hit in enumerate(hits, start=1):
        print(f"  [{index}] {hit.source:<40} близость {hit.score:.3f}")

    print("\n=== 3. Вопрос ===")
    print(f"  {args.question}")

    if args.no_llm:
        print("\n=== 4. Контекст, который ушёл бы модели ===")
        for index, hit in enumerate(hits, start=1):
            print(f"\n[{index}] {hit.source}\n{hit.text[:400]}")
        return 0

    print("\n=== 4. Ответ локальной модели ===")
    llm = build_llm(settings.llm)
    agent = RagAgent(settings, retriever=retriever, llm=llm)

    started = time.perf_counter()
    try:
        answer = agent.answer(args.question, top_k=args.top_k, max_context_chars=3000)
    except Exception as exc:  # noqa: BLE001
        print(f"  Ошибка: {exc}")
        return 1
    elapsed = time.perf_counter() - started

    print()
    print(answer.text)
    print()
    print(f"  время: {elapsed:.1f} с, фрагментов: {answer.used_chunks}, модель: {llm.model_name}")
    if answer.source_lines():
        print("  источники:")
        for line in answer.source_lines():
            print(f"    {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
