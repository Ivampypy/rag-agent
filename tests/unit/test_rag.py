"""Тесты RAG-связки: промпт, ответ, источники."""

from __future__ import annotations

import sys
import unittest
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from rag_agent.config import EmbeddingsSettings, VectorStoreSettings, load_settings  # noqa: E402
from rag_agent.embeddings import HashEmbedder  # noqa: E402
from rag_agent.indexing import IndexBuilder, Retriever  # noqa: E402
from rag_agent.prompts import NO_CONTEXT_ANSWER, build_context, build_messages  # noqa: E402
from rag_agent.rag import Answer, RagAgent  # noqa: E402
from rag_agent.vectorstore import MemoryVectorStore  # noqa: E402

DOCUMENTS = [
    {
        "doc_id": "d1",
        "text": "Ноутбук стоит 120000 рублей. Гарантия два года.",
        "source": "price.txt",
        "suffix": ".txt",
    },
    {
        "doc_id": "d2",
        "text": "Корм для собак продаётся в зоомагазине рядом с домом.",
        "source": "pets.txt",
        "suffix": ".txt",
    },
]


class FakeLLM:
    """Заглушка вместо GigaChat 4: запоминает промпт, возвращает фиксированный ответ."""

    def __init__(self, text: str = "Ноутбук стоит 120000 рублей [1].") -> None:
        self.text = text
        self.calls: list[list[dict]] = []

    @property
    def model_name(self) -> str:
        return "fake"

    def chat(self, messages, **kwargs):
        self.calls.append(list(messages))
        return self.text


class PromptTests(unittest.TestCase):
    def test_context_numbers_sources(self):
        chunks = [
            type("C", (), {"text": "Первый фрагмент", "source": "a.txt", "score": 0.9})(),
            type("C", (), {"text": "Второй фрагмент", "source": "b.txt", "score": 0.5})(),
        ]
        context = build_context(chunks)
        self.assertIn("[1] a.txt", context)
        self.assertIn("[2] b.txt", context)
        self.assertIn("Первый фрагмент", context)

    def test_context_respects_max_chars(self):
        chunks = [
            type("C", (), {"text": "x" * 100, "source": "a.txt", "score": 0.9})(),
            type("C", (), {"text": "y" * 100, "source": "b.txt", "score": 0.5})(),
        ]
        context = build_context(chunks, max_chars=120)
        self.assertIn("a.txt", context)
        self.assertNotIn("b.txt", context)

    def test_messages_have_system_and_question(self):
        chunks = [type("C", (), {"text": "факт", "source": "a.txt", "score": 0.9})()]
        messages = build_messages("Что почём?", chunks)
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("ТОЛЬКО", messages[0]["content"])
        self.assertEqual(messages[1]["role"], "user")
        self.assertIn("Что почём?", messages[1]["content"])
        self.assertIn("факт", messages[1]["content"])

    def test_empty_chunks_give_plain_question(self):
        messages = build_messages("Вопрос", [])
        self.assertEqual(messages[1]["content"], "Вопрос")


class RagAgentTests(unittest.TestCase):
    def setUp(self):
        settings = load_settings().ensure_dirs()
        self.settings = replace(
            settings,
            embeddings=EmbeddingsSettings(provider="hash", model="hash-bow", dimension=256),
            vectorstore=VectorStoreSettings(provider="memory", collection="rag_test"),
        )
        self.store = MemoryVectorStore("rag_test")
        self.embedder = HashEmbedder(256)
        IndexBuilder(self.settings, embedder=self.embedder, store=self.store).build(DOCUMENTS)
        self.retriever = Retriever(self.settings, embedder=self.embedder, store=self.store)

    def test_answer_uses_llm_and_returns_sources(self):
        llm = FakeLLM()
        agent = RagAgent(self.settings, retriever=self.retriever, llm=llm)
        answer = agent.answer("сколько стоит ноутбук")

        self.assertIsInstance(answer, Answer)
        self.assertEqual(answer.text, "Ноутбук стоит 120000 рублей [1].")
        self.assertTrue(answer.has_context)
        self.assertGreaterEqual(answer.used_chunks, 1)
        self.assertEqual(len(llm.calls), 1)
        self.assertIn("price.txt", llm.calls[0][1]["content"])

    def test_source_lines_are_readable(self):
        agent = RagAgent(self.settings, retriever=self.retriever, llm=FakeLLM())
        answer = agent.answer("ноутбук")
        for line in answer.source_lines():
            self.assertRegex(line, r"^\[\d+\] .+ \(близость \d\.\d\d\)$")

    def test_empty_question_raises(self):
        agent = RagAgent(self.settings, retriever=self.retriever, llm=FakeLLM())
        with self.assertRaises(ValueError):
            agent.answer("   ")

    def test_no_context_skips_llm(self):
        llm = FakeLLM()
        empty_store = MemoryVectorStore("empty")
        retriever = Retriever(self.settings, embedder=self.embedder, store=empty_store)
        agent = RagAgent(self.settings, retriever=retriever, llm=llm)

        answer = agent.answer("что-то очень далёкое")
        self.assertEqual(answer.text, NO_CONTEXT_ANSWER)
        self.assertEqual(answer.used_chunks, 0)
        self.assertEqual(llm.calls, [], "модель не должна вызываться без контекста")


if __name__ == "__main__":
    unittest.main(verbosity=2)
