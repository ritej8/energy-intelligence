"""Generate, store and read the LLM explanation of an event.

Rules: Phase 3 values (priority, score) come from the events table; the LLM only explains. The API
keeps working when the LLM or the RAG is down: failures become a status, never a crash. A failed
regeneration never overwrites an explanation that was generated successfully.
"""

import logging

from sqlalchemy.orm import Session

from backend.app.api import schemas
from backend.app.db.models import Event, Explanation, ExplanationSource, PipelineRun
from backend.app.integrations.llm_gateway import LlmGateway, LlmNotConfigured
from backend.app.integrations.rag_gateway import RagGateway, RagUnavailable, Retrieval
from backend.app.integrations.rag_query import build_retrieval_query
from backend.app.repositories import events as events_repo
from backend.app.api.queries import ExplanationQuery
from backend.app.repositories import explanations as explanations_repo
from backend.app.repositories import incidents as incidents_repo
from backend.app.services.errors import LlmNotConfiguredError, NotFoundError
from backend.llm.LLMadapter import LLMError
from backend.llm.explainer import ExplanationError
from backend.llm.prompts import PROMPT_VERSION
from backend.llm.prompts_rag import PROMPT_VERSION_RAG
from backend.llm.rag_explainer import RagExplanationService

log = logging.getLogger("energyguard.api")

SUCCESS = ("ok", "ok_with_issues")


def _facts(event: Event) -> schemas.ExplanationFacts:
    return schemas.ExplanationFacts(priority=event.priority, priority_points=event.priority_points,
                                    max_score=event.max_score)


def _out(event: Event, language: str, row: Explanation | None) -> schemas.ExplanationOut:
    if row is None:
        return schemas.ExplanationOut(event_id=event.id, language=language, status="not_generated",
                                      facts=_facts(event))
    sources = [schemas.ExplanationSourceOut(
        label=chr(64 + s.rank), rank=s.rank, doc_id=s.doc_id, title=s.title, url=s.url, page=s.page,
        score=s.score, excerpt=s.excerpt, cited=s.cited) for s in row.sources]
    return schemas.ExplanationOut(
        id=row.id, event_id=event.id, language=language, status=row.status, prompt_version=row.prompt_version,
        model=row.model, content=row.content, issues=row.issues or [], sources=sources,
        retrieval_query=row.retrieval_query, retrieval_note=row.retrieval_note, error_message=row.error_message,
        input_tokens=row.input_tokens, output_tokens=row.output_tokens, total_tokens=row.total_tokens,
        latency_seconds=row.latency_seconds, created_at=row.created_at, facts=_facts(event))


def _event(session: Session, run: PipelineRun, event_id: int) -> Event:
    event = events_repo.get_event(session, run.id, event_id)
    if event is None:
        raise NotFoundError(f"Event {event_id} not found")
    return event


def get_explanation(session: Session, run: PipelineRun, event_id: int, language: str) -> schemas.ExplanationOut:
    event = _event(session, run, event_id)
    return _out(event, language, explanations_repo.latest(session, event.id, language))


def generate_explanation(session: Session, run: PipelineRun, event_id: int, language: str, force: bool,
                         llm: LlmGateway, rag: RagGateway) -> schemas.ExplanationOut:
    event = _event(session, run, event_id)
    existing = explanations_repo.latest(session, event.id, language)
    if existing is not None and existing.status in SUCCESS and not force:
        return _out(event, language, existing)          # already explained: no new LLM call

    try:
        adapter = llm.get_adapter()
    except LlmNotConfigured as exc:
        raise LlmNotConfiguredError(str(exc)) from None

    evidence = event.evidence
    query = build_retrieval_query(evidence)
    try:
        retrieval = rag.retrieve(query.text)
    except RagUnavailable as exc:
        log.warning("reference documents unavailable: %s", exc)
        retrieval = Retrieval([], "Reference documents are unavailable: this explanation has no sources.")

    # Do not hold a database connection during the LLM call, which can last a minute.
    event_id_value = event.id
    session.commit()

    attempted_version = PROMPT_VERSION_RAG if retrieval.passages else PROMPT_VERSION
    status, content, error, usage, issues, cited = None, None, None, {}, [], []
    prompt_version = model = None
    try:
        outcome = RagExplanationService(adapter).explain(
            evidence, [p.for_prompt() for p in retrieval.passages], language)
        result = outcome.result
        issues = [{"code": i.code, "detail": i.detail} for i in result.issues]
        content = result.explanation.model_dump()
        status = "ok_with_issues" if issues else "ok"
        prompt_version, model, cited = result.prompt_version, result.model, outcome.cited_labels
        usage = dict(input_tokens=result.input_tokens, output_tokens=result.output_tokens,
                     total_tokens=result.total_tokens, latency_seconds=result.latency_seconds)
    except LLMError as exc:
        status = "provider_error"
        error = (f"The LLM provider is unavailable (HTTP {exc.status_code}). Try again later."
                 if exc.status_code else f"The LLM call failed: {exc}")
    except ExplanationError as exc:
        status, error = "validation_error", str(exc)

    if status not in SUCCESS and existing is not None and existing.status in SUCCESS:
        # a failed regeneration keeps the explanation that already worked; the failure is only reported
        failed = Explanation(event_id=event_id_value, language=language, status=status, error_message=error,
                             prompt_version=attempted_version, retrieval_query=query.text,
                             retrieval_note=retrieval.note, issues=[])
        return _out(event, language, failed)

    row = Explanation(
        event_id=event_id_value, language=language, status=status, content=content, error_message=error,
        prompt_version=prompt_version or attempted_version, model=model, issues=issues, retrieval_query=query.text, retrieval_note=retrieval.note, **usage)
    if status in SUCCESS:
        row.sources = [ExplanationSource(
            rank=i, chunk_id=p.chunk_id, doc_id=p.doc_id, title=p.title, url=p.url, page=p.page, score=p.score,
            excerpt=p.text, cited=p.label in cited) for i, p in enumerate(retrieval.passages, start=1)]
    explanations_repo.replace(session, event_id_value, language, row)
    session.commit()
    return _out(event, language, explanations_repo.latest(session, event_id_value, language))


# ---- lists (read-only: they never need the LLM or the RAG) -------------------------------------------

def _summary(event: Event, row: Explanation | None, n_sources: int, n_cited: int,
             language: str) -> schemas.ExplanationSummary:
    content = (row.content or {}) if row is not None else {}
    return schemas.ExplanationSummary(
        explanation_id=row.id if row is not None else None, event_id=event.id, incident_id=event.incident_id,
        building_id=event.building_id, priority=event.priority, priority_points=event.priority_points,
        language=row.language if row is not None else language,
        status=row.status if row is not None else "not_generated",
        prompt_version=row.prompt_version if row is not None else None, model=row.model if row is not None else None,
        summary=content.get("summary"), n_sources=n_sources if row is not None else 0,
        n_cited=n_cited if row is not None else 0, n_issues=len(row.issues or []) if row is not None else 0,
        created_at=row.created_at if row is not None else None)


def list_explanations(session: Session, run: PipelineRun, q: ExplanationQuery) -> schemas.Page[schemas.ExplanationSummary]:
    """Stored explanations of the active export (an event without one is not listed: see incident_explanations)."""
    filters = explanations_repo.ExplanationFilters(
        event_id=q.event_id, incident_id=q.incident_id, building_id=q.building_id, priority=q.priority,
        status=q.status, language=q.language)
    rows, total = explanations_repo.list_summaries(session, run.id, filters, q.sort_by, q.order == "desc",
                                                   q.page, q.page_size)
    items = [_summary(event, row, n_sources, n_cited, row.language) for row, event, n_sources, n_cited in rows]
    return schemas.Page[schemas.ExplanationSummary](items=items, total=total, page=q.page, page_size=q.page_size)


def get_explanation_by_id(session: Session, run: PipelineRun, explanation_id: int) -> schemas.ExplanationOut:
    found = explanations_repo.get_with_event(session, run.id, explanation_id)
    if found is None:
        raise NotFoundError(f"Explanation {explanation_id} not found")
    row, event = found
    return _out(event, row.language, row)


def incident_explanations(session: Session, run: PipelineRun, incident_id: int,
                          language: str) -> schemas.IncidentExplanations:
    if not incidents_repo.incident_exists(session, run.id, incident_id):
        raise NotFoundError(f"Incident {incident_id} not found")
    rows = explanations_repo.incident_summaries(session, run.id, incident_id, language)
    items = [_summary(event, row, n_sources, n_cited, language) for event, row, n_sources, n_cited in rows]
    return schemas.IncidentExplanations(
        incident_id=incident_id, language=language, total_events=len(items),
        explained_events=sum(i.status in SUCCESS for i in items), items=items)
