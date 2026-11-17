
import time

from backend.llm.LLMadapter import LLMAdapter, LLMResponse


class FakeLLMAdapter(LLMAdapter):

    def __init__(
        self,
        response: str,
        model: str = "fake-model",
        error: Exception | None = None,
        delay: float = 0
    ):
        self._response = response
        self._model = model
        self._error = error
        self._delay = delay
        self.calls = []

    def generate(self, system: str, user: str) -> LLMResponse:

        # 1. Record the call
        self.calls.append({
            "system": system,
            "user": user
        })

        # 2. Simulate a delay
        time.sleep(self._delay)

        # 3. Simulate an error if configured
        if self._error is not None:
            raise self._error

        # 4. Return the response
        return LLMResponse(
            text=self._response,
            model=self._model
        )
