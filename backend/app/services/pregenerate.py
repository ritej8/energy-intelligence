"""Generate the explanations of the most severe events in advance (for a demo, or to warm the cache).

    python -m backend.app.services.pregenerate --top 10 --priority haute

Explanations are stored in PostgreSQL, so they are shown even if the LLM is unavailable later.
Events that already have an explanation are skipped without calling the LLM.
"""

import argparse
import time

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from backend.app.integrations.llm_gateway import LlmGateway
from backend.app.integrations.rag_gateway import RagGateway
from backend.app.repositories import events as events_repo
from backend.app.repositories import runs as runs_repo
from backend.app.services.errors import NoActiveRunError
from backend.app.services.explanations import SUCCESS, generate_explanation


def pregenerate(engine: Engine, llm: LlmGateway, rag: RagGateway, *, top: int = 10, language: str = "fr",
                priority: list[str] | None = None, failure_pause: float = 10.0, sleep=time.sleep,
                log=print) -> dict[str, int]:
    counts: dict[str, int] = {}
    with Session(engine, expire_on_commit=False) as session:
        run = runs_repo.get_active_run(session)
        if run is None:
            raise NoActiveRunError()
        events, _ = events_repo.list_events(
            session, run.id, events_repo.EventFilters(priority=priority), "priority", True, 1, top)
        ids = [e.id for e in events]
        session.commit()
        for event_id in ids:
            result = generate_explanation(session, run, event_id, language, False, llm, rag)
            counts[result.status] = counts.get(result.status, 0) + 1
            log(f"event {event_id}: {result.status}" + (f" ({result.error_message})" if result.error_message else ""))
            if result.status not in SUCCESS:
                sleep(failure_pause)           # let a provider overload (HTTP 503) calm down
    return counts


def main() -> int:
    from sqlalchemy import create_engine
    from backend.app.core.config import get_settings
    from backend.app.services.errors import LlmNotConfiguredError

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--top", type=int, default=10, help="number of events, most severe first")
    parser.add_argument("--language", choices=["fr", "en"], default="fr")
    parser.add_argument("--priority", action="append", choices=["faible", "moyenne", "haute"])
    args = parser.parse_args()
    settings = get_settings()
    try:
        counts = pregenerate(create_engine(settings.database_url), LlmGateway(settings), RagGateway(settings),
                             top=args.top, language=args.language, priority=args.priority)
    except (NoActiveRunError, LlmNotConfiguredError) as exc:
        print(f"Error: {exc or type(exc).__name__}")
        return 1
    print("Done:", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
