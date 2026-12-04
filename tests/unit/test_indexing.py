"""Тесты индексации: чанки -> векторы -> хранилище -> поиск."""

from __future__ import annotations

import sys
import unittest
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from rag_agent.config import (  # noqa: E402
    EmbeddingsSettings,
    VectorStoreSettings,
    load_settings,
)
from rag_agent.embeddings import HashEmbedder  # noqa: E402
from rag_agent.indexing import IndexBuilder, IndexingError, Retriever  # noqa: E402
from rag_agent.vectorstore import MemoryVectorStore  # noqa: E402

DOCUMENTS = [
    {
        "doc_id": "d1",
        "text": "Ноутбук стоит 120000 рублей. Гарантия два года. Доставка по Москве бесплатно.",
        "source": "price.txt",
        "suffix": ".txt",
    },
    {
        "doc_id": "d2",
        "text": "Собака любит гулять в парке. Корм для собак продаётся в зоомагазине рядом с домом.",
        "source": "pets.txt",
        "suffix": ".txt",
    },
]


def make_settings():
    settings = load_settings().ensure_dirs()
    return replace(
        settings,
        embeddings=EmbeddingsSettings(provider="hash", model="hash-bow", dimension=256),
        vectorstore=VectorStoreSettings(provider="memory", collection="test_collection"),
    ).ensure_dirs()


class IndexBuilderTests(unittest.TestCase):
    def setUp(self):
        self.settings = make_settings()
        self.store = MemoryVectorStore("test_collection")
        self.embedder = HashEmbedder(256)
        self.builder = IndexBuilder(
            self.settings,
            embedder=self.embedder,
            store=self.store,
        )

    def test_build_reports_stats(self):
        stats = self.builder.build(DOCUMENTS)
        self.assertEqual(stats.documents, 2)
        self.assertGreaterEqual(stats.chunks, 2)
        self.assertEqual(stats.vectors, stats.chunks)
        self.assertEqual(self.store.count(), stats.chunks)

    def test_rebuild_does_not_duplicate(self):
        first = self.builder.build(DOCUMENTS)
        second = self.builder.build(DOCUMENTS, rebuild=True)
        self.assertEqual(first.chunks, second.chunks)
        self.assertEqual(self.store.count(), second.chunks)

    def test_empty_documents_raise(self):
        with self.assertRaises(IndexingError):
            self.builder.build([])

    def test_limit(self):
        stats = self.builder.build(DOCUMENTS, limit=1)
        self.assertEqual(stats.documents, 1)


class RetrieverTests(unittest.TestCase):
    def setUp(self):
        self.settings = make_settings()
        self.store = MemoryVectorStore("test_collection")
        self.embedder = HashEmbedder(256)
        IndexBuilder(self.settings, embedder=self.embedder, store=self.store).build(DOCUMENTS)
        self.retriever = Retriever(self.settings, embedder=self.embedder, store=self.store)

    def test_finds_relevant_chunk(self):
        hits = self.retriever.search("сколько стоит ноутбук", top_k=2)
        self.assertTrue(hits)
        self.assertIn("Ноутбук", hits[0].text)
        self.assertEqual(hits[0].doc_id, "d1")

    def test_empty_query_returns_nothing(self):
        self.assertEqual(self.retriever.search("   "), [])

    def test_scores_are_sorted(self):
        hits = self.retriever.search("собака парк", top_k=3)
        scores = [hit.score for hit in hits]
        self.assertEqual(scores, sorted(scores, reverse=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
