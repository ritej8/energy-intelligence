"""Access to the LLM provider. Optional: without a key the API still serves every Phase 3 result."""

import json
import os
from pathlib import Path

from backend.app.core.config import Settings


class LlmNotConfigured(Exception):
    """No usable LLM. `code` is a stable public reason (shown by /health); the message is for the logs only."""

    def __init__(self, message: str, code: str = "not_configured"):
        super().__init__(message)
        self.code = code


class LlmGateway:
    def __init__(self, settings: Settings, adapter=None):
        self._settings = settings
        self._adapter = adapter          # tests inject a fake adapter here

    def get_adapter(self):
        if self._adapter is not None:
            return self._adapter
        if not self._settings.llm_enabled:
            raise LlmNotConfigured("The LLM is disabled (LLM_ENABLED=false).", "disabled")
        path = Path(self._settings.llm_config_path)
        if not path.exists():
            raise LlmNotConfigured(f"LLM configuration not found ({path.name}).", "config_missing")
        key = self._settings.gemini_api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise LlmNotConfigured("GEMINI_API_KEY is not set.", "api_key_missing")
        os.environ.setdefault("GEMINI_API_KEY", key)      # the adapter reads the key from the environment
        config = json.loads(path.read_text(encoding="utf-8"))
        try:
            from backend.llm.gemini_adapter import GeminiAPIAdapter
            from backend.llm.LLMadapter import LLMError
        except ImportError:
            raise LlmNotConfigured("The google-genai package is not installed.", "sdk_missing") from None
        try:
            self._adapter = GeminiAPIAdapter(config)
        except LLMError as exc:
            raise LlmNotConfigured(str(exc), "invalid_config") from None
        return self._adapter

    def status(self) -> tuple[str, str | None]:
        """('ok' | 'not_configured', public code). It never calls the provider (no cost, no quota)."""
        try:
            self.get_adapter()
            return "ok", None
        except LlmNotConfigured as exc:
            return "not_configured", exc.code
