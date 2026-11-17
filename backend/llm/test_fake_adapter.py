
import pytest

from backend.llm.fake_adapter import FakeLLMAdapter
from backend.llm.LLMadapter import LLMResponse


def test_fake_adapter_returns_response():
    # Arrange
    adapter = FakeLLMAdapter(response="Test response")

    # Act
    result = adapter.generate(
        system="You are an energy assistant.",
        user="Explain this anomaly."
    )

    # Assert
    assert isinstance(result, LLMResponse)
    assert result.text == "Test response"
    assert result.model == "fake-model"


def test_fake_adapter_records_calls():
    # Arrange
    adapter = FakeLLMAdapter(response="Test response")

    # Act
    adapter.generate(
        system="You are an energy assistant.",
        user="Explain this anomaly."
    )

    # Assert
    assert len(adapter.calls) == 1
    assert adapter.calls[0]["system"] == "You are an energy assistant."
    assert adapter.calls[0]["user"] == "Explain this anomaly."


def test_fake_adapter_raises_error():
    # Arrange
    adapter = FakeLLMAdapter(
        response="Test response",
        error=TimeoutError("API timeout")
    )

    # Act + Assert
    with pytest.raises(TimeoutError, match="API timeout"):
        adapter.generate(
            system="You are an energy assistant.",
            user="Explain this anomaly."
        )


def test_fake_adapter_records_call_even_when_error_occurs():
    # Arrange
    adapter = FakeLLMAdapter(
        response="Test response",
        error=TimeoutError("API timeout")
    )

    # Act + Assert
    with pytest.raises(TimeoutError):
        adapter.generate(
            system="System instructions",
            user="Explain anomaly"
        )

    # Verify that the failed request was recorded
    assert len(adapter.calls) == 1
    assert adapter.calls[0]["user"] == "Explain anomaly"


def test_fake_adapter_simulates_delay():
    # Arrange
    adapter = FakeLLMAdapter(
        response="Test response",
        delay=0.5
    )

    # Act
    import time
    start = time.perf_counter()

    result = adapter.generate(
        system="System instructions",
        user="Explain anomaly"
    )

    elapsed = time.perf_counter() - start

    # Assert
    assert result.text == "Test response"
    assert elapsed >= 0.5
def test_fake_adapter_reports_latency_and_tokens():
    adapter = FakeLLMAdapter(response="one two three", delay=0.2)
    result = adapter.generate(system="a b", user="c d e")
    assert result.latency_seconds >= 0.2
    assert (result.input_tokens, result.output_tokens, result.total_tokens) == (5, 3, 8)

def test_llm_error_is_an_exception():
    from backend.llm.LLMadapter import LLMError
    with pytest.raises(LLMError, match="boom"):
        raise LLMError("boom")