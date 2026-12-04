"""Юнит-тесты парсинга, конфига и загрузчика.

Запуск (только стандартная библиотека, без pytest):

    python -m unittest discover -s tests -t .

"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from rag_agent.config import load_settings  # noqa: E402
from rag_agent.ingestion.loader import DocumentLoader  # noqa: E402
from rag_agent.ingestion.parsers import PARSERS, parse_file, parser_for  # noqa: E402
from rag_agent.ingestion.parsers.base import UnsupportedFormatError  # noqa: E402
from rag_agent.utils.paths import ensure_dir, find_project_root, resolve_path  # noqa: E402
from rag_agent.utils.text import clean_text  # noqa: E402

# Временные каталоги создаём внутри проекта: системный TEMP может быть
# недоступен, а .h/ уже исключён из Git.
# mkdtemp не используем: он ставит owner-only DACL, под который ограниченный
# токен процесса не всегда попадает. Обычный mkdir наследует ACL проекта.
TMP_ROOT = PROJECT_ROOT / ".h" / "tmp"


def make_temp_dir() -> Path:
    ensure_dir(TMP_ROOT)
    path = TMP_ROOT / f"case-{uuid.uuid4().hex[:12]}"
    path.mkdir()
    return path


def cleanup_temp_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


class PathsTests(unittest.TestCase):
    def test_project_root_is_repository(self):
        root = find_project_root()
        self.assertTrue((root / "config" / "settings.toml").exists())
        self.assertTrue((root / "src" / "rag_agent").is_dir())

    def test_resolve_relative_and_absolute(self):
        root = find_project_root()
        self.assertEqual(resolve_path(root, "data/raw"), (root / "data" / "raw").resolve())
        absolute = Path(tempfile.gettempdir())
        self.assertEqual(resolve_path(root, absolute), absolute)

    def test_ensure_dir_is_idempotent(self):
        tmp = make_temp_dir()
        self.addCleanup(cleanup_temp_dir, tmp)
        target = tmp / "a" / "b"
        self.assertEqual(ensure_dir(target), target)
        self.assertEqual(ensure_dir(target), target)
        self.assertTrue(target.is_dir())


class ConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = load_settings()

    def test_paths_are_absolute_and_anchored(self):
        paths = self.settings.paths
        for name, value in paths.anchors().items():
            self.assertTrue(value.is_absolute(), f"{name} должен быть абсолютным")
            self.assertTrue(str(value).startswith(str(paths.root)), f"{name} вне корня проекта")

    def test_chroma_lives_under_index(self):
        self.assertEqual(self.settings.paths.chroma.parent, self.settings.paths.index)
        self.assertEqual(self.settings.paths.chroma.name, "chroma")

    def test_chunking_defaults_are_consistent(self):
        chunking = self.settings.chunking
        self.assertGreater(chunking.chunk_size, 0)
        self.assertLess(chunking.chunk_overlap, chunking.chunk_size)

    def test_registry_covers_configured_extensions(self):
        missing = self.settings.ingestion.allowed_suffixes - set(PARSERS)
        self.assertEqual(missing, set(), f"для расширений нет парсера: {missing}")


class CleanTextTests(unittest.TestCase):
    def test_collapses_spaces_and_blank_lines(self):
        raw = "Привет \t  мир\r\n\r\n\r\n\r\nвторая   строка  "
        self.assertEqual(clean_text(raw), "Привет мир\n\nвторая строка")

    def test_removes_control_and_zero_width(self):
        self.assertEqual(clean_text("a\u200bb\x00c"), "abc")

    def test_raises_on_non_string(self):
        with self.assertRaises(TypeError):
            clean_text(None)


class ParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = load_settings()

    def setUp(self):
        self.dir = make_temp_dir()
        self.addCleanup(cleanup_temp_dir, self.dir)

    def make(self, name: str, content: str, encoding: str = "utf-8") -> Path:
        path = self.dir / name
        path.write_text(content, encoding=encoding)
        return path

    def test_txt(self):
        path = self.make("note.txt", "Заголовок\n\nТекст заметки.")
        self.assertEqual(parse_file(path, self.settings.ingestion), "Заголовок\n\nТекст заметки.")

    def test_cp1251_fallback(self):
        path = self.make("old.txt", "Привет мир", encoding="cp1251")
        self.assertEqual(parse_file(path, self.settings.ingestion), "Привет мир")

    def test_csv_becomes_pipe_rows(self):
        path = self.make("table.csv", "имя;возраст\nАня;30\nБоб;25\n")
        self.assertEqual(
            parse_file(path, self.settings.ingestion),
            "имя | возраст\nАня | 30\nБоб | 25",
        )

    def test_html_drops_scripts(self):
        path = self.make(
            "page.html",
            "<html><head><title>t</title><script>alert(1)</script></head>"
            "<body><h1>Заголовок</h1><p>Первый абзац.</p><p>Второй.</p></body></html>",
        )
        text = parse_file(path, self.settings.ingestion)
        self.assertIn("Заголовок", text)
        self.assertIn("Первый абзац.", text)
        self.assertNotIn("alert", text)

    def test_json_is_pretty_printed(self):
        path = self.make("data.json", '{"a": 1, "b": [2, 3]}')
        text = parse_file(path, self.settings.ingestion)
        self.assertIn('"a": 1', text)

    def test_broken_json_raises(self):
        path = self.make("bad.json", "{oops")
        with self.assertRaises(Exception):
            parse_file(path, self.settings.ingestion)

    def test_unsupported_suffix(self):
        path = self.make("archive.zip", "PK")
        self.assertIsNone(parser_for(path))
        with self.assertRaises(UnsupportedFormatError):
            parse_file(path, self.settings.ingestion)


class LoaderTests(unittest.TestCase):
    def setUp(self):
        self._tmp = make_temp_dir()
        self.addCleanup(cleanup_temp_dir, self._tmp)
        self.raw = self._tmp / "raw"
        ensure_dir(self.raw)
        self.settings = load_settings().ensure_dirs()

    def write(self, name: str, content: str) -> Path:
        path = self.raw / name
        ensure_dir(path.parent)
        path.write_text(content, encoding="utf-8")
        return path

    def test_loads_and_exports_documents(self):
        self.write("a.txt", "Первый документ.")
        self.write("sub/b.md", "# Второй\n\nс текстом")
        self.write(".hidden.txt", "секрет")
        self.write("skip.exe", "binary")

        loader = DocumentLoader(self.settings, raw_dir=self.raw)
        documents, errors = loader.load_all()

        self.assertEqual(errors, [])
        self.assertEqual(sorted(doc.relative_source for doc in documents), ["a.txt", "sub/b.md"])
        for document in documents:
            self.assertEqual(len(document.doc_id), 16)
            self.assertGreater(document.chars, 0)

    def test_doc_id_is_stable_between_runs(self):
        self.write("stable.txt", "Одинаковый текст")
        loader = DocumentLoader(self.settings, raw_dir=self.raw)
        first = loader.load_file(self.raw / "stable.txt")
        second = loader.load_file(self.raw / "stable.txt")
        self.assertEqual(first.doc_id, second.doc_id)
        self.assertEqual(first.metadata["content_sha256"], second.metadata["content_sha256"])

    def test_export_jsonl_roundtrip(self):
        self.write("one.txt", "Раз")
        loader = DocumentLoader(self.settings, raw_dir=self.raw)
        documents, _ = loader.load_all()
        output = self._tmp / "out" / "documents.jsonl"
        target = loader.export_jsonl(documents, output)

        self.assertTrue(target.exists())
        lines = target.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        record = json.loads(lines[0])
        self.assertEqual(record["source"], "one.txt")
        self.assertEqual(record["text"], "Раз")
        self.assertIn("content_sha256", record)

    def test_errors_are_collected_not_raised(self):
        self.write("broken.json", "{oops")
        self.write("good.txt", "нормальный")
        loader = DocumentLoader(self.settings, raw_dir=self.raw)
        documents, errors = loader.load_all()
        self.assertEqual(len(documents), 1)
        self.assertEqual(len(errors), 1)
        self.assertIn("broken.json", errors[0][1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
