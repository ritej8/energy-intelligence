
"""Gemini implementation of LLMAdapter.

Rules:
- System and user text are sent separately.
- 429 and 5xx errors are retried with exponential backoff.
- max_retries counts retries after the initial attempt.
- Other failures become LLMError immediately.
- API keys and provider error messages are never exposed.
"""

import os
import time

from google import genai
from google.genai import errors, types

from backend.llm.LLMadapter import LLMAdapter, LLMError, LLMResponse


BASE_WAIT_SECONDS = 1
REQUIRED_CONFIG = ("model", "timeout", "max_retries")


def _is_retryable(status_code: int) -> bool:
    """Return True for rate-limit and server errors."""
    return status_code == 429 or status_code >= 500


class GeminiAPIAdapter(LLMAdapter):

    def __init__(self, config: dict, client=None, sleep=time.sleep):

        missing = [key for key in REQUIRED_CONFIG if key not in config]

        if missing:
            raise LLMError(
                f"LLM configuration is missing: {', '.join(missing)}."
            )

        self._model = config["model"]
        self._max_retries = int(config["max_retries"])
        self._sleep = sleep

        if self._max_retries < 0:
            raise LLMError("max_retries cannot be negative.")

        if client is None:
            api_key = os.getenv("GEMINI_API_KEY")

            if not api_key:
                raise LLMError("GEMINI_API_KEY is not set.")

            try:
                client = genai.Client(
                    api_key=api_key,
                    http_options=types.HttpOptions(
                        timeout=int(config["timeout"] * 1000)
                    ),
                )
            except Exception:
                raise LLMError(
                    "Failed to initialize Gemini client."
                ) from None

        self._client = client

    def generate(self, system: str, user: str) -> LLMResponse:

        for attempt in range(self._max_retries + 1):

            start = time.perf_counter()

            try:
                response = self._client.models.generate_content(
                    model=self._model,
                    contents=user,
                    config=types.GenerateContentConfig(
                        system_instruction=system
                    ),
                )

            except errors.APIError as exc:

                status_code = exc.code

                if (
                    _is_retryable(status_code)
                    and attempt < self._max_retries
                ):
                    wait_time = BASE_WAIT_SECONDS * (2 ** attempt)
                    self._sleep(wait_time)
                    continue

                print("Gemini HTTP status:", status_code)

                raise LLMError(
                    "Gemini API request failed.",
                    status_code=status_code
                ) from None

            except Exception as exc:

                raise LLMError(
                    f"Unexpected error while calling Gemini "
                    f"({type(exc).__name__})."
                ) from None

            latency = time.perf_counter() - start

            return self._to_response(response, latency)

        raise LLMError("Gemini API request failed.")

    def _to_response(self, response, latency: float) -> LLMResponse:

        text = getattr(response, "text", None)

        if text is None or not text.strip():
            raise LLMError("Gemini returned an empty response.")

        usage = getattr(response, "usage_metadata", None)

        return LLMResponse(
            text=text,
            model=self._model,
            input_tokens=getattr(
                usage, "prompt_token_count", None
            ),
            output_tokens=getattr(
                usage, "candidates_token_count", None
            ),
            total_tokens=getattr(
                usage, "total_token_count", None
            ),
            latency_seconds=latency,
        )
