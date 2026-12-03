from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db.models import PipelineRun


def get_active_run(session: Session) -> PipelineRun | None:
    return session.scalar(select(PipelineRun).where(PipelineRun.is_active))
