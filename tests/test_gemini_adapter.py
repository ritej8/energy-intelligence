"""Tests for GeminiAPIAdapter.

Every test uses a fake client, so no network and no API key are needed, except the
last one (marked `integration`), which calls the real API and is skipped without a key.

Contract the adapter must follow (the tests rely on it):
  GeminiAPIAdapter(config, client=fake_client, sleep=sleeps.append)
  - it calls client.models.generate_content(model=..., contents=<user text>, config=<GenerateContentConfig>)
    with KEYWORD arguments; config.system_instruction holds the system text
  - max_retries = number of retries AFTER the first attempt (max_retries=3 -> at most 4 calls)
  - waits between attempts: 1, 2, 4 ... seconds, passed to sleep()
  - only 429 and 5xx errors are retried; any other failure becomes an LLMError at once
  - config["timeout"] is in SECONDS; the SDK wants MILLISECONDS
  - the module does `from google import genai` and builds genai.Client(...) when no client is given
"""
import json
import os
import traceback
from pathlib import Path
from types import SimpleNamespace

import pytest
from dotenv import load_dotenv
from google.genai import errors

from backend.llm.gemini_adapter import GeminiAPIAdapter
from backend.llm.LLMadapter import LLMError, LLMResponse

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")          # lets the integration test see a key stored in .env

CONFIG = {"model": "test-model", "timeout": 30, "max_retries": 3}


# ---------------------------------------------------------------- helpers

class FakeGenaiClient:
    """Mimics client.models.generate_content(...). `outcomes` is a list of
    responses (returned) or exceptions (raised), consumed one per call."""

    def __init__(self, outcomes):
        self._outcomes = list(outcomes)
        self.calls = []
        self.models = self                       # so client.models.generate_content works

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def make_adapter(outcomes):
    client = FakeGenaiClient(outcomes)
    sleeps = []
    adapter = GeminiAPIAdapter(CONFIG, client=client, sleep=sleeps.append)
    return adapter, client, sleeps


def ok_response(text="OK", prompt=10, output=2):
    usage = SimpleNamespace(prompt_token_count=prompt, candidates_token_count=output,
                            total_token_count=prompt + output)
    return SimpleNamespace(text=text, usage_metadata=usage)


def api_error(code, status, message="error"):
    """Same classes and fields as the real SDK: 4xx -> ClientError, 5xx -> ServerError."""
    cls = errors.ServerError if code >= 500 else errors.ClientError
    return cls(code, {"error": {"code": code, "message": message, "status": status}})


def rate_limit_error():      # 429 is a ClientError too: the adapter must check the CODE
    return api_error(429, "RESOURCE_EXHAUSTED", "quota exceeded")


def server_error():
    return api_error(503, "UNAVAILABLE", "overloaded")


def auth_error():
    return api_error(401, "UNAUTHENTICATED", "bad key")


# ---------------------------------------------------------------- normal behaviour

def test_normal_call_returns_text_tokens_and_latency():
    adapter, client, _ = make_adapter([ok_response("Hello", prompt=10, output=2)])

    result = adapter.generate(system="Be brief.", user="Say hello.")

    assert isinstance(result, LLMResponse)
    assert result.text == "Hello"
    assert result.model == "test-model"
    assert (result.input_tokens, result.output_tokens, result.total_tokens) == (10, 2, 12)
    assert result.latency_seconds is not None and result.latency_seconds >= 0
    assert len(client.calls) == 1


def test_system_and_user_are_sent_separately():
    adapter, client, _ = make_adapter([ok_response("Answer")])

    adapter.generate(system="RULES", user="QUESTION")

    call = client.calls[0]
    assert call["model"] == "test-model"
    assert call["contents"] == "QUESTION"
    assert call["config"].system_instruction == "RULES"
    assert "RULES" not in call["contents"]


def test_missing_usage_data_gives_none_tokens():
    adapter, _, _ = make_adapter([SimpleNamespace(text="Valid answer", usage_metadata=None)])

    result = adapter.generate(system="RULES", user="QUESTION")

    assert result.text == "Valid answer"
    assert (result.input_tokens, result.output_tokens, result.total_tokens) == (None, None, None)


# ---------------------------------------------------------------- retries

def test_retries_then_succeeds_with_growing_waits():
    adapter, client, sleeps = make_adapter([rate_limit_error(), rate_limit_error(), ok_response("Done")])

    result = adapter.generate(system="RULES", user="QUESTION")

    assert result.text == "Done"
    assert len(client.calls) == 3
    assert sleeps == [1, 2]


def test_server_error_is_retried_too():
    adapter, client, sleeps = make_adapter([server_error(), ok_response("Back")])

    assert adapter.generate(system="RULES", user="QUESTION").text == "Back"
    assert len(client.calls) == 2
    assert sleeps == [1]


def test_gives_up_after_max_retries_with_llm_error():
    adapter, client, sleeps = make_adapter([server_error() for _ in range(4)])

    with pytest.raises(LLMError):
        adapter.generate(system="RULES", user="QUESTION")

    assert len(client.calls) == 4          # first try + 3 retries
    assert sleeps == [1, 2, 4]


def test_authentication_error_is_not_retried():
    adapter, client, sleeps = make_adapter([auth_error()])

    with pytest.raises(LLMError):
        adapter.generate(system="RULES", user="QUESTION")

    assert len(client.calls) == 1
    assert sleeps == []


def test_llm_error_keeps_the_status_code_but_not_the_provider_message():
    adapter, _, _ = make_adapter([api_error(403, "PERMISSION_DENIED", "secret detail from provider")])

    with pytest.raises(LLMError) as exc_info:
        adapter.generate(system="RULES", user="QUESTION")

    assert exc_info.value.status_code == 403
    assert "secret detail" not in str(exc_info.value)


def test_unexpected_exception_is_wrapped_and_not_retried():
    adapter, client, sleeps = make_adapter([ConnectionError("network down")])

    with pytest.raises(LLMError):
        adapter.generate(system="RULES", user="QUESTION")

    assert len(client.calls) == 1
    assert sleeps == []


# ---------------------------------------------------------------- bad answers

@pytest.mark.parametrize("text", [None, "", "   "])
def test_empty_answer_raises_llm_error(text):
    adapter, client, sleeps = make_adapter([SimpleNamespace(text=text, usage_metadata=None)])

    with pytest.raises(LLMError, match="empty response"):
        adapter.generate(system="RULES", user="QUESTION")

    assert len(client.calls) == 1
    assert sleeps == []


# ---------------------------------------------------------------- key and configuration

def test_missing_api_key_raises_llm_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        GeminiAPIAdapter(CONFIG)


def test_api_key_never_appears_in_errors(monkeypatch):
    fake_key = "FAKE_GEMINI_KEY_12345"
    adapter, client, _ = make_adapter([api_error(400, "INVALID_ARGUMENT", f"Invalid API key: {fake_key}")])

    with pytest.raises(LLMError) as exc_info:
        adapter.generate(system="RULES", user="QUESTION")

    shown = "".join(traceback.format_exception(exc_info.value))     # what a log or a traceback would print
    assert fake_key not in str(exc_info.value)
    assert fake_key not in shown
    assert len(client.calls) == 1


def test_timeout_is_converted_to_milliseconds(monkeypatch):
    created = {}

    class RecordingClient:
        def __init__(self, **kwargs):
            created.update(kwargs)

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr("backend.llm.gemini_adapter.genai.Client", RecordingClient)

    GeminiAPIAdapter({**CONFIG, "timeout": 30})

    assert created["http_options"].timeout == 30_000
    assert created["api_key"] == "fake-key"


# ---------------------------------------------------------------- real API (only with: pytest -m integration)

@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="no GEMINI_API_KEY: real API test skipped")
def test_real_api_answers_ok():
    real_config = json.loads((ROOT / "config" / "llm.json").read_text(encoding="utf-8"))
    adapter = GeminiAPIAdapter(real_config)

    result = adapter.generate(system="You are a helpful assistant. Follow instructions exactly.",
                              user="Reply with OK only.")

    assert isinstance(result, LLMResponse)
    assert result.text.strip()
    assert result.model == real_config["model"]
    assert result.latency_seconds >= 0
