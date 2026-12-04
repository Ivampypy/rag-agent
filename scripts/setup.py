#!/usr/bin/env python
"""CLI: первичная установка проекта для нового пользователя.

Делает ровно то, что написано в README, но с проверками: не переустанавливает
уже установленное, не качает уже скачанные модели, понятно сообщает, чего не хватает.

Примеры:

    python scripts/setup.py            # показать план
    python scripts/setup.py --run      # выполнить
    python scripts/setup.py --run --with-gigachat4
"""

from __future__ import annotations

import argparse
import importlib.util
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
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

DEFAULT_CHAT_MODEL = "qwen2.5:7b"
DEFAULT_EMBEDDING_MODEL = "bge-m3"


def have_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def ollama_models(base_url: str) -> set[str]:
    try:
        with urllib.request.urlopen(f"{base_url.rstrip('/')}/api/tags", timeout=5) as response:
            import json

            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return set()
    return {item.get("name", "").split(":")[0] for item in payload.get("models", [])}


def run(command: list[str]) -> bool:
    print(f"  $ {' '.join(command)}")
    try:
        completed = subprocess.run(command, cwd=PROJECT_ROOT, check=False)
    except FileNotFoundError:
        print(f"  ! команда не найдена: {command[0]}")
        return False
    if completed.returncode != 0:
        print(f"  ! код возврата {completed.returncode}")
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Первичная установка rag-agent.")
    parser.add_argument("--run", action="store_true", help="выполнить шаги (без флага — только план)")
    parser.add_argument(
        "--with-gigachat4",
        action="store_true",
        help="дополнительно подготовить профиль GigaChat 4 (нужен llama.cpp и GGUF)",
    )
    args = parser.parse_args(argv)

    settings = load_settings().ensure_dirs()
    steps: list[tuple[str, list[str]]] = []

    print("=== Проверка ===")
    print(f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")

    if sys.version_info < (3, 11):
        print("! Нужен Python 3.11 или новее")
        return 1

    if not have_module("chromadb"):
        steps.append(("векторное хранилище", [sys.executable, "-m", "pip", "install", "-e", ".[vectorstore]"]))
    if not have_module("pypdf"):
        steps.append(("парсеры PDF/DOCX/XLSX", [sys.executable, "-m", "pip", "install", "-e", ".[parsers]"]))

    if shutil.which("ollama") is None:
        print("! Не найден Ollama: установите с https://ollama.com и запустите 'ollama serve'")
        return 1

    present = ollama_models(settings.embeddings.base_url)
    if present:
        print(f"Ollama отвечает, моделей: {len(present)}")
    else:
        print("! Ollama не отвечает — запустите 'ollama serve'")
        return 1

    if DEFAULT_CHAT_MODEL.split(":")[0] not in present:
        steps.append((f"модель {DEFAULT_CHAT_MODEL}", ["ollama", "pull", DEFAULT_CHAT_MODEL]))
    if DEFAULT_EMBEDDING_MODEL.split(":")[0] not in present:
        steps.append((f"модель {DEFAULT_EMBEDDING_MODEL}", ["ollama", "pull", DEFAULT_EMBEDDING_MODEL]))

    if args.with_gigachat4:
        print()
        print("GigaChat 4: нужны GGUF и llama-server.")
        print("  1) hf download ai-sage/GigaChat4-37B-A4B-GGUF --include \"GigaChat4-37B-A4B-Q4_K_M/*.gguf\" --local-dir .\\models\\gguf")
        print("  2) сборка llama.cpp: см. docs/decisions.md")
        print("  3) .\\scripts\\serve_llm.ps1")

    print()
    if not steps:
        print("Всё готово. Дальше: python scripts/parse_documents.py && python scripts/build_index.py")
        return 0

    print("=== План ===")
    for index, (title, command) in enumerate(steps, start=1):
        print(f"{index}. {title}")
        print(f"   {' '.join(command)}")

    if not args.run:
        print()
        print("Это только план. Выполнить: python scripts/setup.py --run")
        return 0

    print()
    print("=== Выполнение ===")
    failures = 0
    for title, command in steps:
        print(f"{title}:")
        if not run(command):
            failures += 1

    print()
    if failures:
        print(f"Шагов с ошибками: {failures}. Проверь вывод выше (обычно это сеть или права).")
        return 1
    print("Готово. Дальше: python scripts/parse_documents.py && python scripts/build_index.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
