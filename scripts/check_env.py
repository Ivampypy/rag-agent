#!/usr/bin/env python
"""CLI: проверить, готова ли машина запускать агента.

Проверяет по порядку: Python, конфиг, каталоги, ChromaDB, Ollama (эмбеддинги),
llama-server + GGUF (GigaChat 4), модель эмбеддингов, готовность индекса.

Код возврата 0 — всё критичное на месте, 1 — чего-то не хватает.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import socket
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

OK = "OK  "
WARN = "WARN"
FAIL = "FAIL"


def report(status: str, title: str, detail: str = "") -> None:
    print(f"[{status}] {title}" + (f" — {detail}" if detail else ""))


def check_python() -> bool:
    version = sys.version_info
    good = version >= (3, 11)
    report(OK if good else FAIL, "Python", f"{version.major}.{version.minor}.{version.micro}")
    return good


def check_module(name: str, hint: str, *, critical: bool) -> bool:
    found = importlib.util.find_spec(name) is not None
    if found:
        report(OK, f"пакет {name}", "установлен")
    else:
        report(WARN if not critical else FAIL, f"пакет {name}", hint)
    return found


def http_json(url: str, timeout: float = 3.0) -> dict | list | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None


def port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def check_ollama(base_url: str, required_model: str) -> bool:
    host, _, port = base_url.replace("http://", "").partition(":")
    port_number = int(port or 11434)
    if not port_open(host, port_number):
        report(WARN, "Ollama", f"порт {port_number} закрыт — запусти 'ollama serve'")
        return False

    tags = http_json(f"{base_url.rstrip('/')}/api/tags")
    if tags is None:
        report(WARN, "Ollama", "не ответила на /api/tags")
        return False

    names = [model.get("name", "") for model in tags.get("models", [])]
    report(OK, "Ollama", f"запущена, моделей: {len(names)}")

    present = any(name.split(":")[0] == required_model.split(":")[0] for name in names)
    if present:
        report(OK, "модель эмбеддингов", required_model)
    else:
        report(WARN, "модель эмбеддингов", f"нет {required_model}. Скачать: ollama pull {required_model}")
    return present


def check_llama_server(settings_paths_root: Path, base_url: str) -> bool:
    host, _, port = base_url.replace("http://", "").partition(":")
    port_number = int((port or "8080").split("/")[0])
    if port_open(host, port_number):
        models = http_json(f"{base_url.rstrip('/')}/models")
        if models:
            names = [item.get("id", "") for item in models.get("data", [])]
            report(OK, "llama-server", f"на :{port_number}, моделей: {', '.join(names) or '—'}")
            return True
        report(WARN, "llama-server", f"порт {port_number} открыт, но /v1/models не отвечает")
        return False

    report(WARN, "llama-server", f"порт {port_number} закрыт — GigaChat 4 ещё не поднята")

    server = settings_paths_root / "vendor" / "llama.cpp" / "build" / "bin" / "Release" / "llama-server.exe"
    report(OK if server.exists() else WARN, "бинарник llama-server", str(server) if server.exists() else "не собран")
    return False


def check_gguf(root: Path) -> bool:
    candidates = sorted((root / "models").rglob("*.gguf")) if (root / "models").exists() else []
    if not candidates:
        report(WARN, "веса GigaChat 4", "нет *.gguf в models/ — смотри scripts/serve_llm.ps1")
        return False
    total = sum(path.stat().st_size for path in candidates)
    report(OK, "веса GigaChat 4", f"{len(candidates)} файл(ов), {total / 1024**3:.1f} ГБ")
    return True


def check_index(settings) -> bool:
    chroma_dir = settings.paths.chroma
    if not chroma_dir.exists() or not any(chroma_dir.iterdir()):
        report(WARN, "индекс ChromaDB", "пусто — собери: python scripts/build_index.py")
        return False
    size = sum(path.stat().st_size for path in chroma_dir.rglob("*") if path.is_file())
    report(OK, "индекс ChromaDB", f"{size / 1024**2:.1f} МБ в {chroma_dir}")
    return True


def main() -> int:
    print("=== Проверка окружения rag-agent ===\n")
    settings = load_settings().ensure_dirs()

    check_python()
    report(OK, "конфиг", str(settings.paths.config_file))
    for name, path in settings.paths.anchors().items():
        report(OK if path.exists() else WARN, f"каталог {name}", str(path))

    print()
    check_module("chromadb", 'pip install -e ".[vectorstore]"', critical=True)
    check_module("pypdf", 'pip install -e ".[parsers]"', critical=False)

    print()
    check_ollama(settings.embeddings.base_url, settings.embeddings.model)
    check_llama_server(settings.paths.root, settings.llm.base_url)
    check_gguf(settings.paths.root)

    print()
    check_index(settings)

    print()
    print("Подсказки:")
    print("  · По умолчанию используется Qwen2.5-7B (Apache 2.0) — коммерчески чистая.")
    print("  · GigaChat 4 37B-A4B (23.3 ГБ) — только личное некоммерческое использование:")
    print("    --config config/settings.gigachat4-37b.toml")
    print("  · GigaChat 4 708B-A41B (MIT, для коммерции): --config config/settings.gigachat4-708b.toml")
    print("  · Лицензии моделей: docs/licensing.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
