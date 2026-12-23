class NotFoundError(Exception):
    """The requested resource does not exist in the active run."""


class NoActiveRunError(Exception):
    """No Phase 3 export has been imported (or none is active)."""


class LlmNotConfiguredError(Exception):
    """Generating an explanation was requested but no LLM is available."""


class UnprocessableError(Exception):
    """The request is well formed but cannot be answered as asked (for example, too many buckets)."""

    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


class ConflictError(Exception):
    """The requested state transition is not valid for the resource."""


class ReplayEngineUnavailableError(Exception):
    """The replay worker required for this operation is unavailable."""
