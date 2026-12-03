from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from backend.app.db.models import Event, Explanation, ExplanationSource


def latest(session: Session, event_id: int, language: str) -> Explanation | None:
    stmt = (select(Explanation).where(Explanation.event_id == event_id, Explanation.language == language)
            .options(selectinload(Explanation.sources)).order_by(Explanation.created_at.desc(), Explanation.id.desc())
            .limit(1))
    return session.scalar(stmt)


def replace(session: Session, event_id: int, language: str, row: Explanation) -> Explanation:
    """One stored explanation per (event, language): the new one replaces the old one."""
    session.execute(delete(Explanation).where(Explanation.event_id == event_id, Explanation.language == language))
    session.flush()
    session.add(row)
    session.flush()
    return row


@dataclass
class ExplanationFilters:
    event_id: int | None = None
    incident_id: int | None = None
    building_id: int | None = None
    priority: list[str] | None = None
    status: list[str] | None = None
    language: str | None = None


SORTS = {"created_at": (Explanation.created_at,), "priority": (Event.priority_points, Event.max_score)}


def _latest_ids(language: str | None = None):
    """One stored explanation per (event, language): the most recent one (the invariant already holds, this is a guard)."""
    stmt = select(func.max(Explanation.id)).group_by(Explanation.event_id, Explanation.language)
    return stmt.where(Explanation.language == language) if language else stmt


def _source_counts():
    """Scalar subqueries, so the list stays ONE query (no query per row)."""
    total = (select(func.count()).where(ExplanationSource.explanation_id == Explanation.id).scalar_subquery())
    cited = (select(func.count()).where(ExplanationSource.explanation_id == Explanation.id,
                                        ExplanationSource.cited.is_(True)).scalar_subquery())
    return total.label("n_sources"), cited.label("n_cited")


def list_summaries(session: Session, run_id: int, f: ExplanationFilters, sort_by: str, descending: bool,
                   page: int, page_size: int):
    """[(Explanation, Event, n_sources, n_cited)] of the events of the run, and the total."""
    conditions = [Event.run_id == run_id, Explanation.id.in_(_latest_ids(f.language))]
    for column, value in ((Explanation.event_id, f.event_id), (Event.incident_id, f.incident_id),
                          (Event.building_id, f.building_id), (Explanation.language, f.language)):
        if value is not None:
            conditions.append(column == value)
    if f.priority:
        conditions.append(Event.priority.in_(f.priority))
    if f.status:
        conditions.append(Explanation.status.in_(f.status))
    base = select(Explanation).join(Event, Event.id == Explanation.event_id).where(*conditions)
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    order = [c.desc() if descending else c.asc() for c in SORTS[sort_by]] + [Explanation.id]
    n_sources, n_cited = _source_counts()
    stmt = (select(Explanation, Event, n_sources, n_cited).join(Event, Event.id == Explanation.event_id)
            .where(*conditions).order_by(*order).limit(page_size).offset((page - 1) * page_size))
    return list(session.execute(stmt).all()), total


def incident_summaries(session: Session, run_id: int, incident_id: int, language: str):
    """[(Event, Explanation | None, n_sources, n_cited)] for every event of the incident, one query."""
    n_sources, n_cited = _source_counts()
    stmt = (select(Event, Explanation, n_sources, n_cited)
            .outerjoin(Explanation, (Explanation.event_id == Event.id) & Explanation.id.in_(_latest_ids(language)))
            .where(Event.run_id == run_id, Event.incident_id == incident_id)
            .order_by(Event.priority_points.desc(), Event.max_score.desc(), Event.id))
    return list(session.execute(stmt).all())


def get_with_event(session: Session, run_id: int, explanation_id: int):
    """(Explanation with its sources, Event) when the explanation belongs to the run, else None."""
    stmt = (select(Explanation, Event).join(Event, Event.id == Explanation.event_id)
            .where(Explanation.id == explanation_id, Event.run_id == run_id)
            .options(selectinload(Explanation.sources)))
    row = session.execute(stmt).first()
    return (row[0], row[1]) if row else None
