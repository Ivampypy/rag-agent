#!/usr/bin/env python
"""CLI: задать вопрос по своим документам.

Примеры:

    python scripts/ask.py "сколько стоит ноутбук"
    python scripts/ask.py "что решили на встрече" --top-k 3
    python scripts/ask.py "..." --config config/settings.ollama.toml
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
from rag_agent.llm import LLMError  # noqa: E402
from rag_agent.rag import RagAgent  # noqa: E402
from rag_agent.vectorstore import VectorStoreError  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Вопрос по локальным документам (RAG).")
    parser.add_argument("question", nargs="+", help="текст вопроса")
    parser.add_argument("--config", type=Path, default=None, help="альтернативный settings.toml")
    parser.add_argument("--top-k", type=int, default=5, help="сколько фрагментов подмешать")
    parser.add_argument("--max-context", type=int, default=6000, help="лимит символов контекста")
    parser.add_argument("--sources", action="store_true", help="показать все найденные фрагменты")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    question = " ".join(args.question).strip()
    settings = load_settings(args.config)

    agent = RagAgent(settings)
    try:
        answer = agent.answer(
            question,
            top_k=args.top_k,
            max_context_chars=args.max_context,
        )
    except (LLMError, VectorStoreError, ValueError) as exc:
        print(f"Ошибка: {exc}")
        return 1
    finally:
        agent.close()

    print()
    print(answer.text)
    print()

    if answer.source_lines():
        print("Источники:")
        for line in answer.source_lines():
            print(f"  {line}")

    if args.sources:
        print()
        for index, chunk in enumerate(answer.sources, start=1):
            print(f"--- [{index}] {chunk.source} ---")
            print(chunk.text[:500])
            print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
