"""One error shape for the whole API, stable for the frontend:

    {"code": "not_found", "message": "Event 12 not found", "details": null}
    {"code": "validation_error", "message": "...", "details": [{"field": "start_to", "message": "...", "type": "..."}]}

`code` never changes (switch on it in Angular); `message` is for humans. Nothing internal is ever returned:
no stack trace, no file path, no connection URL, no value taken from a provider error.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.services.errors import (
    ConflictError, LlmNotConfiguredError, NoActiveRunError, NotFoundError, ReplayEngineUnavailableError,
    UnprocessableError,
)

log = logging.getLogger("energyguard.api")


class ErrorDetail(BaseModel):
    field: str | None = None       # name of the query / path parameter concerned
    message: str
    type: str | None = None


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] | None = None


# Documented on every route in /openapi.json, so a generated client knows them.
ERROR_RESPONSES = {
    404: {"model": ErrorResponse, "description": "The resource does not exist"},
    422: {"model": ErrorResponse, "description": "Invalid parameters (see `details`)"},
    503: {"model": ErrorResponse, "description": "A required service is unavailable"},
    409: {"model": ErrorResponse, "description": "The operation conflicts with the resource's current state"},
}


def _response(status: int, code: str, message: str, details: list[ErrorDetail] | None = None) -> JSONResponse:
    body = ErrorResponse(code=code, message=message, details=details)
    return JSONResponse(status_code=status, content=body.model_dump(exclude_none=False))


def _field(loc: tuple) -> str | None:
    parts = [str(p) for p in loc if p not in ("query", "path", "body")]
    return ".".join(parts) or None


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        details = []
        for error in exc.errors():
            message = str(error.get("msg", "Invalid value")).removeprefix("Value error, ")
            details.append(ErrorDetail(field=_field(error.get("loc", ())), message=message, type=error.get("type")))
        return _response(422, "validation_error", "Some parameters are invalid.", details)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException):
        codes = {404: ("not_found", "Route not found."), 405: ("method_not_allowed", "Method not allowed.")}
        code, message = codes.get(exc.status_code, ("http_error", "The request could not be processed."))
        return _response(exc.status_code, code, message)

    @app.exception_handler(NotFoundError)
    async def not_found(_: Request, exc: NotFoundError):
        return _response(404, "not_found", str(exc))

    @app.exception_handler(UnprocessableError)
    async def unprocessable(_: Request, exc: UnprocessableError):
        return _response(422, "validation_error", str(exc), [ErrorDetail(field=exc.field, message=str(exc))])

    @app.exception_handler(ConflictError)
    async def conflict(_: Request, exc: ConflictError):
        return _response(409, "simulation_state_conflict", str(exc))

    @app.exception_handler(ReplayEngineUnavailableError)
    async def replay_engine_unavailable(_: Request, __: ReplayEngineUnavailableError):
        return _response(503, "replay_engine_unavailable", "The replay worker is unavailable.")

    @app.exception_handler(NoActiveRunError)
    async def no_run(_: Request, __: NoActiveRunError):
        return _response(503, "no_active_run", "No Phase 3 export is loaded. Import the data first.")

    @app.exception_handler(LlmNotConfiguredError)
    async def no_llm(_: Request, exc: LlmNotConfiguredError):
        log.warning("explanation requested but the LLM is not available: %s", exc)     # the reason stays in the logs
        return _response(503, "llm_not_configured", "The explanation service is not configured.")

    @app.exception_handler(OperationalError)
    @app.exception_handler(InterfaceError)
    async def database_down(_: Request, exc: Exception):
        log.error("database unavailable: %s", type(exc).__name__)       # the message may contain the URL: not logged
        return _response(503, "database_unavailable", "The database is not reachable. Try again later.")

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception):
        log.exception("unexpected error")
        return _response(500, "internal_error", "Unexpected error.")
