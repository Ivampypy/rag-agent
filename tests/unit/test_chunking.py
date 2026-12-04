"""Тесты нарезки на чанки."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from rag_agent.chunking import TextSplitter, chunk_document, chunk_documents  # noqa: E402
from rag_agent.config import ChunkingSettings  # noqa: E402


class SplitterTests(unittest.TestCase):
    def setUp(self):
        self.settings = ChunkingSettings(chunk_size=200, chunk_overlap=40)
        self.splitter = TextSplitter(self.settings)

    def test_short_text_is_single_chunk(self):
        text = "Короткий текст."
        chunks = self.splitter.split(text)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0], (text, 0, len(text)))

    def test_empty_text_gives_no_chunks(self):
        self.assertEqual(self.splitter.split(""), [])
        self.assertEqual(self.splitter.split("   \n\n  "), [])

    def test_chunks_map_to_source_offsets(self):
        text = "\n\n".join(f"Абзац номер {number}. " + "слово " * 30 for number in range(10))
        chunks = self.splitter.split(text)
        self.assertGreater(len(chunks), 1)
        for chunk_text, start, end in chunks:
            self.assertEqual(chunk_text, text[start:end])
            self.assertGreater(end, start)

    def test_chunks_do_not_exceed_size_plus_overlap(self):
        text = " ".join(["слово"] * 500)
        chunks = self.splitter.split(text)
        limit = self.settings.chunk_size + self.settings.chunk_overlap
        for chunk_text, _, _ in chunks:
            self.assertLessEqual(len(chunk_text), limit, f"чанк длиной {len(chunk_text)}")

    def test_overlap_between_neighbours(self):
        text = "\n".join(f"Строка {number} с текстом." for number in range(40))
        chunks = self.splitter.split(text)
        self.assertGreater(len(chunks), 1)
        for previous, current in zip(chunks, chunks[1:]):
            self.assertLess(current[1], previous[2], "соседние чанки должны перекрываться")

    def test_text_without_separators_is_hard_split(self):
        text = "x" * 1000
        chunks = self.splitter.split(text)
        self.assertGreater(len(chunks), 1)
        # Чанки покрывают текст без пропусков: каждый — подстрока,
        # соседние непрерывны, последний доходит до конца.
        self.assertEqual(chunks[0][1], 0)
        self.assertEqual(chunks[-1][2], len(text))
        for chunk_text, start, end in chunks:
            self.assertEqual(chunk_text, text[start:end])
        for previous, current in zip(chunks, chunks[1:]):
            self.assertLess(current[1], previous[2])

    def test_hard_split_without_overlap_restores_text(self):
        splitter = TextSplitter(ChunkingSettings(chunk_size=100, chunk_overlap=0))
        text = "x" * 1000
        chunks = splitter.split(text)
        self.assertEqual("".join(chunk_text for chunk_text, _, _ in chunks), text)

    def test_zero_overlap(self):
        splitter = TextSplitter(ChunkingSettings(chunk_size=100, chunk_overlap=0))
        text = "\n\n".join(["абзац " * 20] * 5)
        chunks = splitter.split(text)
        for previous, current in zip(chunks, chunks[1:]):
            self.assertEqual(current[1], previous[2])


class ChunkDocumentTests(unittest.TestCase):
    def test_ids_and_metadata(self):
        settings = ChunkingSettings(chunk_size=100, chunk_overlap=20)
        text = "\n\n".join(f"Пункт {number}." for number in range(30))
        chunks = chunk_document("abc123", text, source="docs/a.txt", settings=settings)

        self.assertGreater(len(chunks), 1)
        for index, chunk in enumerate(chunks):
            self.assertEqual(chunk.chunk_id, f"abc123:{index:05d}")
            self.assertEqual(chunk.doc_id, "abc123")
            self.assertEqual(chunk.index, index)
            self.assertEqual(chunk.metadata["source"], "docs/a.txt")
            self.assertEqual(chunk.metadata["chunk_index"], index)

    def test_chunk_documents_accepts_dicts(self):
        documents = [
            {"doc_id": "d1", "text": "Первый документ.", "source": "a.txt", "suffix": ".txt"},
            {"doc_id": "d2", "text": "Второй документ.", "source": "b.txt", "suffix": ".txt"},
        ]
        chunks = chunk_documents(documents, ChunkingSettings())
        self.assertEqual([chunk.doc_id for chunk in chunks], ["d1", "d2"])
        self.assertEqual(chunks[1].metadata["suffix"], ".txt")


if __name__ == "__main__":
    unittest.main(verbosity=2)
