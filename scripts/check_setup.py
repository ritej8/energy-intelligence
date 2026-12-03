"""Diagnostic de l'installation : verifie chaque etape et dit quoi faire en cas d'echec.

    python scripts\\check_setup.py

Il ne modifie rien (aucune table creee, aucune donnee ecrite) et n'affiche jamais de mot de passe ni de cle.
"""

import importlib
import importlib.util
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OK, FAIL, WARN = "[OK]    ", "[ECHEC] ", "[AVERT.]"
results: list[tuple[str, str, str | None]] = []


def report(status: str, text: str, hint: str | None = None) -> None:
    results.append((status, text, hint))
    print(f"{status} {text}", flush=True)
    if hint:
        print(f"         -> {hint}")


def check_files() -> None:
    required = ["alembic.ini", "backend/app/main.py", "backend/app/db/models.py", "backend/app/db/migrate.py",
                "backend/llm/rag_explainer.py", "backend/llm/prompts_rag.py"]
    missing = [f for f in required if not (ROOT / f).exists()]
    if not list((ROOT / "backend/app/db/migrations/versions").glob("*.py")):
        missing.append("backend/app/db/migrations/versions/*.py")
    if missing:
        report(FAIL, "Fichiers du zip manquants : " + ", ".join(missing),
               "recopie le contenu du zip a la racine du projet (voir la liste des dossiers)")
    else:
        report(OK, "Fichiers du zip presents")
    for f in ("backend/llm/explainer.py", "backend/llm/explanation_validator.py", "backend/llm/prompts.py"):
        if not (ROOT / f).exists():
            report(FAIL, f"Ton fichier {f} est introuvable",
                   "lance ce script depuis la racine du projet energy-intelligence")
    if (ROOT / "backend/app/db/init_db.py").exists():
        report(WARN, "L'ancien backend/app/db/init_db.py existe encore", "supprime-le : il vidait la base")


def check_packages() -> None:
    needed = {"fastapi": "fastapi", "uvicorn": "uvicorn", "sqlalchemy": "SQLAlchemy", "psycopg": "psycopg",
              "alembic": "alembic", "pydantic_settings": "pydantic-settings", "pandas": "pandas", "pyarrow": "pyarrow",
              "httpx": "httpx"}
    missing = []
    for module, dist in needed.items():
        try:
            importlib.import_module(module)
        except ImportError:
            missing.append(dist)
    if missing:
        report(FAIL, "Paquets Python manquants : " + ", ".join(missing),
               "pip install -r requirements.txt -r requirements-api.txt   (dans le meme Python que celui qui lance le script)")
    else:
        versions = ", ".join(f"{d} {metadata.version(d)}" for d in ("fastapi", "SQLAlchemy", "alembic"))
        report(OK, f"Paquets de l'API installes ({versions}, Python {sys.version.split()[0]})")
    for module, dist, role in (("google.genai", "google-genai", "les explications"), ("chromadb", "chromadb", "les sources RAG")):
        try:
            found = importlib.util.find_spec(module) is not None       # looks for the package without importing it (chromadb is slow to import)
        except ImportError:
            found = False
        if found:
            report(OK, f"{dist} installe ({role})")
        else:
            report(WARN, f"{dist} n'est pas installe : {role} seront desactivees", f"pip install {dist}")


def settings():
    from backend.app.core.config import get_settings
    return get_settings()


def check_config() -> None:
    from sqlalchemy.engine import make_url
    s = settings()
    url = make_url(s.database_url)
    report(OK, f"DATABASE_URL -> base '{url.database}' sur {url.host or 'socket'}:{url.port or '-'} (utilisateur {url.username})")
    if (ROOT / ".env").exists():
        report(OK, "Fichier .env trouve")
    else:
        report(WARN, "Pas de fichier .env a la racine", "copie .env.example en .env (les valeurs par defaut conviennent pour la base)")
    import os
    has_key = bool(s.gemini_api_key or os.getenv("GEMINI_API_KEY"))
    report(OK if has_key else WARN, "Cle GEMINI_API_KEY " + ("trouvee" if has_key else "absente : les explications seront desactivees (le reste fonctionne)"),
           None if has_key else "ajoute GEMINI_API_KEY=... dans .env")


def check_database():
    from sqlalchemy import create_engine, text
    engine = create_engine(settings().database_url, connect_args={"connect_timeout": 5})
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        detail = str(exc).lower()
        if "does not exist" in detail:
            hint = "cree la base :  docker compose exec db psql -U energyguard -c \"CREATE DATABASE nom_de_la_base\""
        elif "password" in detail or "authentication" in detail:
            hint = "verifie l'utilisateur et le mot de passe dans DATABASE_URL (energyguard / energyguard par defaut)"
        else:
            hint = "Docker Desktop est-il lance ?  docker compose up -d db   puis   docker compose ps  (etat healthy)"
        report(FAIL, f"Connexion a PostgreSQL impossible ({type(exc).__name__})", hint)
        return None
    report(OK, "PostgreSQL repond")
    return engine


def check_schema(engine) -> bool:
    from backend.app.db.schema import schema_problem
    with engine.connect() as connection:
        problem = schema_problem(connection)
    if problem:
        report(FAIL, "Schema de la base : " + problem.split(" Run:")[0],
               "alembic upgrade head      (si une erreur 'already exists' apparait, la base vient de l'ancien init_db : "
               "cree une base neuve, voir le README)")
        return False
    report(OK, "Schema a jour (migration appliquee)")
    return True


def check_data(engine) -> bool:
    from sqlalchemy import text
    with engine.connect() as c:
        run = c.execute(text("SELECT id, label FROM pipeline_runs WHERE is_active")).first()
        if run is None:
            report(FAIL, "Aucune donnee Phase 3 importee",
                   "lance l'import (commande sur une seule ligne, voir le README ; ajoute --replace)")
            return False
        n = {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in ("events", "incidents", "buildings", "hourly_readings")}
        filled = c.execute(text("SELECT count(*) FILTER (WHERE score IS NOT NULL), count(*) FILTER (WHERE expected_reading IS NOT NULL) "
                                "FROM hourly_readings")).one()
    report(OK, f"Run actif '{run.label}' : {n['events']} evenements, {n['incidents']} incidents, {n['buildings']} batiments, "
               f"{n['hourly_readings']} heures")
    if n["hourly_readings"] and (filled[0] == 0 or filled[1] == 0):
        report(WARN, "Les series n'ont ni 'score' ni 'expected_reading' (ancien export)",
               "refais l'export de la serie dans le notebook Phase 3, puis reimporte avec --replace")
    return True


def check_api() -> None:
    try:
        from fastapi.testclient import TestClient
        from backend.app.main import create_app
        client = TestClient(create_app())
        health = client.get("/api/v1/health").json()
        for name, component in health["components"].items():
            ok = component["status"] == "ok"
            label = {"ok": "ok", "not_configured": "non configure", "error": "erreur"}[component["status"]]
            detail = f" ({component['detail']})" if component.get("detail") else ""
            report(OK if ok else (FAIL if name == "database" else WARN), f"/health : {name} = {label}{detail}")
        overview = client.get("/api/v1/overview")
        if overview.status_code == 200:
            report(OK, "GET /api/v1/overview repond 200")
        else:
            report(FAIL, f"GET /api/v1/overview repond {overview.status_code}", overview.json().get("detail"))
    except Exception as exc:
        report(FAIL, f"L'API ne demarre pas ({type(exc).__name__}: {exc})", "copie ce message pour obtenir de l'aide")


def check_test_database() -> None:
    import os
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        report(OK, "TEST_DATABASE_URL definie (pour pytest tests/api)")
    else:
        report(WARN, "TEST_DATABASE_URL n'est pas definie : pytest tests/api sera ignore pour la partie base de donnees",
               'PowerShell :  $env:TEST_DATABASE_URL = "postgresql+psycopg://energyguard:energyguard@localhost:5432/energyguard_test"')


def timed(label, function, *args):
    """Run one step and say how long it took when it was slow, so that a slow step is easy to spot."""
    import time
    started = time.perf_counter()
    try:
        return function(*args)
    finally:
        elapsed = time.perf_counter() - started
        if elapsed >= 2:
            print(f"         ({label} : {elapsed:.1f} s)", flush=True)


def main() -> int:
    print(f"Diagnostic EnergyGuard - dossier : {ROOT}\n", flush=True)
    check_files()
    check_packages()
    if any(s == FAIL and "Paquets" in t for s, t, _ in results):
        print("\nInstalle d'abord les paquets, puis relance ce script.")
        return 1
    try:
        check_config()
    except Exception as exc:
        report(FAIL, f"Configuration illisible ({type(exc).__name__})", "verifie la syntaxe du fichier .env")
        return 1
    engine = check_database()
    if engine is not None and check_schema(engine) and check_data(engine):
        timed("API /health et /overview : le premier appel ouvre le magasin Chroma, c'est normal", check_api)          # only when the schema is up to date and data is loaded: nothing else to explain
    check_test_database()
    failures = [r for r in results if r[0] == FAIL]
    print(f"\n{len(failures)} echec(s), {sum(r[0] == WARN for r in results)} avertissement(s).")
    if failures:
        print("Corrige le premier echec ci-dessus, puis relance : python scripts\\check_setup.py")
    else:
        print("Tout est pret : uvicorn backend.app.main:app --reload   puis   http://localhost:8000/docs")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
