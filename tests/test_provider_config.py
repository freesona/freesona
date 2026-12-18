#!/usr/bin/env python3
# tests/test_provider_config.py: Python module.
import importlib
import os
import tempfile
import unittest
from unittest.mock import patch


class ProviderConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.config_path = os.path.join(self.tmpdir.name, "config.json")
        self.old_config_path = os.environ.get("CONFIG_FILE_PATH")
        os.environ["CONFIG_FILE_PATH"] = self.config_path

        def restore_env():
            if self.old_config_path is None:
                os.environ.pop("CONFIG_FILE_PATH", None)
            else:
                os.environ["CONFIG_FILE_PATH"] = self.old_config_path

        self.addCleanup(restore_env)
        import utils.config as config_module

        self.config_module = importlib.reload(config_module)

    def test_provider_defaults_to_gemini(self):
        self.assertEqual(self.config_module.get_provider_name(), "gemini")

    def test_provider_can_be_overridden(self):
        self.config_module.save_config({"provider": "openai"})
        self.assertEqual(self.config_module.get_provider_name(), "openai")

    def test_model_name_defaults(self):
        self.assertEqual(
            self.config_module.get_model_name(), "gemini-flash-lite-latest"
        )

    def test_model_name_can_be_overridden(self):
        self.config_module.save_config({"model_name": "custom-model"})
        self.assertEqual(self.config_module.get_model_name(), "custom-model")

    def test_bot_owner_id_can_be_configured(self):
        with patch.dict(os.environ, {"BOT_OWNER_ID": "123456789"}):
            self.assertEqual(self.config_module.get_bot_owner_id(), 123456789)

    def test_empty_bot_owner_id_uses_application_owner(self):
        with patch.dict(os.environ, {"BOT_OWNER_ID": ""}):
            self.assertIsNone(self.config_module.get_bot_owner_id())

    def test_invalid_bot_owner_id_is_rejected(self):
        with patch.dict(os.environ, {"BOT_OWNER_ID": "not-an-id"}):
            with self.assertRaisesRegex(ValueError, "BOT_OWNER_ID"):
                self.config_module.get_bot_owner_id()

    def test_gemini_4_models_are_available(self):
        from utils.config_schema import get_model_choices

        self.assertTrue(
            {
                "gemini-4-carbon",
                "gemini-4-neon",
                "gemini-helium",
                "gemini-4-hydrogen",
            }.issubset(get_model_choices("gemini"))
        )

    def test_embed_footer(self):
        footer = self.config_module.embed_footer("Alice", "Hello World")
        self.assertEqual(footer, "Asked by Alice  •  Hello World")
        # Test truncation
        long_query = "a" * 100
        footer_truncated = self.config_module.embed_footer(
            "Alice", long_query, max_query_len=20
        )
        self.assertTrue(footer_truncated.endswith("…"))
        self.assertEqual(
            len(footer_truncated), len("Asked by Alice  •  ") + 20
        )


if __name__ == "__main__":
    unittest.main()
