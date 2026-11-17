from abc import ABC, abstractmethod
from dataclasses import dataclass


class LLMError(Exception):
    """Raised when an LLM call fails. The rest of the app only knows this error.

    status_code is the HTTP status when there is one. It is safe to log; the message
    of the original provider error is NOT kept, because it could contain secrets.
    """

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class LLMResponse:
    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    latency_seconds: float | None = None


class LLMAdapter(ABC):

    @abstractmethod
    def generate(self, system: str, user: str) -> LLMResponse:
        pass