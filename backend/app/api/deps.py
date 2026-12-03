from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from backend.app.db.models import PipelineRun
from backend.app.integrations.llm_gateway import LlmGateway
from backend.app.integrations.rag_gateway import RagGateway
from backend.app.db.session import get_db
from backend.app.repositories import runs as runs_repo
from backend.app.services.errors import NoActiveRunError

SessionDep = Annotated[Session, Depends(get_db)]


def get_active_run(session: SessionDep) -> PipelineRun:
    run = runs_repo.get_active_run(session)
    if run is None:
        raise NoActiveRunError()
    return run


RunDep = Annotated[PipelineRun, Depends(get_active_run)]


def get_llm(request: Request) -> LlmGateway:
    return request.app.state.llm


def get_rag(request: Request) -> RagGateway:
    return request.app.state.rag


LlmDep = Annotated[LlmGateway, Depends(get_llm)]
RagDep = Annotated[RagGateway, Depends(get_rag)]
