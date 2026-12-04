"""Тесты клиентов локальной LLM: выбор провайдера и тело запроса."""

from __future__ import annotations

import sys
import unittest
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from rag_agent.config import LLMSettings, load_settings  # noqa: E402
from rag_agent.llm import (  # noqa: E402
    LLMError,
    OllamaClient,
    OpenAICompatibleClient,
    build_llm,
)


class FactoryTests(unittest.TestCase):
    def test_llama_cpp_uses_openai_protocol(self):
        settings = LLMSettings(
            provider="llama.cpp",
            model="gigachat4",
            base_url="http://127.0.0.1:8080/v1",
        )
        client = build_llm(settings)
        self.assertIsInstance(client, OpenAICompatibleClient)
        self.assertEqual(client.model_name, "gigachat4")

    def test_sglang_and_vllm_supported(self):
        for provider in ("sglang", "vllm"):
            client = build_llm(replace(LLMSettings(), provider=provider))
            self.assertIsInstance(client, OpenAICompatibleClient)

    def test_ollama_still_works(self):
        client = build_llm(LLMSettings(provider="ollama", model="qwen2.5:7b"))
        self.assertIsInstance(client, OllamaClient)

    def test_unknown_provider_raises(self):
        with self.assertRaises(LLMError):
            build_llm(LLMSettings(provider="gpt-5-cloud"))

    def test_default_profile_is_commercially_usable(self):
        """Дефолт должен быть с разрешительной лицензией: Apache 2.0 у Qwen2.5."""
        llm = load_settings().llm
        self.assertEqual(llm.provider, "ollama")
        # Имя тега — как в `ollama list`: qwen2.5 (без суффикса размера)
        self.assertTrue(llm.model.startswith("qwen2.5"), f"модель: {llm.model}")
        self.assertIn(":11434", llm.base_url)

    def test_gigachat4_profiles_load(self):
        root = PROJECT_ROOT / "config"
        for name, expected_provider in (
            ("settings.gigachat4-708b.toml", "llama.cpp"),
            ("settings.gigachat4-37b.toml", "llama.cpp"),
        ):
            path = root / name
            self.assertTrue(path.exists(), f"нет профиля {name}")
            settings = load_settings(path)
            self.assertEqual(settings.llm.provider, expected_provider)
            self.assertEqual(settings.llm.model, "gigachat4")
            self.assertIn(":8080", settings.llm.base_url)

    def test_project_has_license_file(self):
        license_file = PROJECT_ROOT / "LICENSE"
        self.assertTrue(license_file.exists())
        text = license_file.read_text(encoding="utf-8")
        self.assertIn("MIT License", text)


class PayloadTests(unittest.TestCase):
    def setUp(self):
        self.client = OpenAICompatibleClient(
            "gigachat4",
            base_url="http://127.0.0.1:8080/v1",
            temperature=0.1,
            max_tokens=256,
            reasoning=False,
        )

    def test_payload_has_required_fields(self):
        payload = self.client.build_payload(
            [{"role": "user", "content": "Привет"}],
        )
        self.assertEqual(payload["model"], "gigachat4")
        self.assertEqual(payload["temperature"], 0.1)
        self.assertEqual(payload["max_tokens"], 256)
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["messages"][0]["content"], "Привет")

    def test_reasoning_flag_for_gigachat4(self):
        payload = self.client.build_payload([{"role": "user", "content": "x"}])
        self.assertEqual(payload["chat_template_kwargs"], {"reasoning": False})

        reasoning_client = OpenAICompatibleClient("gigachat4", reasoning=True)
        payload = reasoning_client.build_payload([{"role": "user", "content": "x"}])
        self.assertEqual(payload["chat_template_kwargs"], {"reasoning": True})

    def test_reasoning_none_is_omitted(self):
        client = OpenAICompatibleClient("x", reasoning=None)
        payload = client.build_payload([{"role": "user", "content": "x"}])
        self.assertNotIn("chat_template_kwargs", payload)

    def test_options_override(self):
        payload = self.client.build_payload(
            [{"role": "user", "content": "x"}],
            temperature=0.9,
            options={"top_p": 0.5},
        )
        self.assertEqual(payload["temperature"], 0.9)
        self.assertEqual(payload["top_p"], 0.5)

    def test_unreachable_server_raises_llm_error(self):
        client = OpenAICompatibleClient(
            "gigachat4",
            base_url="http://127.0.0.1:9/v1",
            timeout_seconds=2,
        )
        with self.assertRaises(LLMError):
            client.chat([{"role": "user", "content": "ping"}])


if __name__ == "__main__":
    unittest.main(verbosity=2)
