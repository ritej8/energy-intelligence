from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.services.errors import ReplayEngineUnavailableError

WORKER_LOCK_ID = 73201182026
WORKER_APPLICATION_NAME = "energyguard-replay-worker"


def require_replay_worker(session: Session) -> None:
    available = session.execute(
        text(
            "SELECT EXISTS ("
            "SELECT 1 FROM pg_stat_activity AS activity "
            "JOIN pg_locks AS locks ON locks.pid = activity.pid "
            "WHERE activity.application_name = :application_name "
            "AND activity.datname = current_database() "
            "AND locks.locktype = 'advisory' AND locks.granted"
            ")"
        ),
        {"application_name": WORKER_APPLICATION_NAME},
    ).scalar_one()
    if not available:
        raise ReplayEngineUnavailableError()
