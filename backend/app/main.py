"""FastAPI application.   uvicorn backend.app.main:app --reload"""

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from backend.app.api.errors import register_error_handlers
from backend.app.api.router import api_router
from backend.app.core.config import get_settings
from backend.app.integrations.llm_gateway import LlmGateway
from backend.app.integrations.rag_gateway import RagGateway


def create_app(llm: LlmGateway | None = None, rag: RagGateway | None = None) -> FastAPI:
    """`llm` and `rag` can be replaced (tests); by default they are built from the settings, lazily."""
    settings = get_settings()
    app = FastAPI(title="EnergyGuard API", version="0.2.0",
                  description="Anomalies, incidents and buildings produced by the EnergyGuard Phase 3 pipeline. "
                              "Replay configurations and persisted outputs are isolated from historical tables; "
                              "replay execution is unavailable until its engine is implemented. "
                              "Timestamps are local site time, without a time zone. Errors always have the shape "
                              "{code, message, details}.",
                  generate_unique_id_function=lambda route: route.name)      # operationId = function name
    app.state.llm = llm or LlmGateway(settings)
    app.state.rag = rag or RagGateway(settings)
    app.add_middleware(GZipMiddleware, minimum_size=1000)       # long series: ~10x smaller on the wire
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST"],
                       allow_headers=["*"])

    register_error_handlers(app)

    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
