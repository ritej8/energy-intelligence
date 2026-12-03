from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.api.deps import LlmDep, RagDep, RunDep, SessionDep
from backend.app.api.errors import ERROR_RESPONSES
from backend.app.api.queries import ExplanationQuery, LanguageQuery
from backend.app.api.schemas import ExplanationOut, ExplanationSummary, IncidentExplanations, Language, Page
from backend.app.services import explanations

router = APIRouter(tags=["explanations"], responses=ERROR_RESPONSES)


@router.get("/events/{event_id}/explanation", response_model=ExplanationOut)
def get_explanation(event_id: int, session: SessionDep, run: RunDep, language: Language = "fr"):
    """The stored explanation, or status `not_generated`. Never calls the LLM."""
    return explanations.get_explanation(session, run, event_id, language)


@router.post("/events/{event_id}/explanation", response_model=ExplanationOut)
def generate_explanation(
    event_id: int, session: SessionDep, run: RunDep, llm: LlmDep, rag: RagDep,
    language: Language = "fr",
    force: Annotated[bool, Query(description="generate again even if an explanation already exists")] = False,
):
    """Generate the explanation (can take up to a minute). Returns 200 with `status`: a provider failure is a
    status (`provider_error`, `validation_error`), not an HTTP error. 503 only if no LLM is configured."""
    return explanations.generate_explanation(session, run, event_id, language, force, llm, rag)


@router.get("/explanations", response_model=Page[ExplanationSummary])
def list_explanations(q: Annotated[ExplanationQuery, Query()], session: SessionDep, run: RunDep):
    """Stored explanations (paginated, filterable by event, incident, building, priority, status, language).
    Read-only: it works even when the LLM and the RAG are down. Events without an explanation are not listed here."""
    return explanations.list_explanations(session, run, q)


@router.get("/explanations/{explanation_id}", response_model=ExplanationOut)
def get_explanation_by_id(explanation_id: int, session: SessionDep, run: RunDep):
    """One stored explanation with its content, issues and sources (`cited` tells which passages the text cites)."""
    return explanations.get_explanation_by_id(session, run, explanation_id)


@router.get("/incidents/{incident_id}/explanations", response_model=IncidentExplanations)
def get_incident_explanations(incident_id: int, q: Annotated[LanguageQuery, Query()], session: SessionDep,
                              run: RunDep):
    """Every event of the incident with its explanation status; events without one have status `not_generated`."""
    return explanations.incident_explanations(session, run, incident_id, q.language)
