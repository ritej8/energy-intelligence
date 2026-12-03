from fastapi import APIRouter
from sqlalchemy import text

from backend.app.api.deps import LlmDep, RagDep, SessionDep
from backend.app.api.schemas import ComponentStatus, Health
from backend.app.db.schema import schema_problem

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health)
def get_health(session: SessionDep, llm: LlmDep, rag: RagDep) -> Health:
    """The database is required; the LLM and the RAG are optional and never make the API fail.
    The LLM is not called here (no cost, no quota): only its configuration is checked."""
    try:
        session.execute(text("SELECT 1"))
        problem = schema_problem(session.connection())
        database = ComponentStatus(status="error", detail=problem) if problem else ComponentStatus(status="ok")
    except Exception as exc:
        session.rollback()
        database = ComponentStatus(status="error", detail=type(exc).__name__)
    llm_status, llm_detail = llm.status()
    rag_status, rag_detail = rag.status()
    components = {
        "database": database,
        "llm": ComponentStatus(status=llm_status, detail=llm_detail),
        "rag": ComponentStatus(status=rag_status, detail=rag_detail),
    }
    degraded = database.status == "error" or "error" in (llm_status, rag_status)
    return Health(status="degraded" if degraded else "ok", components=components)
