"""Import a Phase 3 export.

    python -m backend.app.ingestion.cli --label phase3-2026-11 \
        --events data/phase3/events.parquet --incidents data/phase3/incidents.parquet \
        --evidence data/phase3/evidence.jsonl --readings data/phase3/building_timeseries.parquet \
        --buildings data/phase3/buildings.parquet --rules data/phase3/rules.json --replace
"""

import argparse
from pathlib import Path

from sqlalchemy import create_engine

from backend.app.core.config import get_settings
from backend.app.db.schema import schema_problem
from backend.app.ingestion.checks import ImportCheckError
from backend.app.ingestion.importer import import_run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--label", required=True, help="name of this export (unique)")
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--incidents", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--readings", type=Path, help="hourly series (parquet)")
    parser.add_argument("--buildings", type=Path, help="building metadata (parquet or csv)")
    parser.add_argument("--rules", type=Path, help="priority and category rules (json)")
    parser.add_argument("--replace", action="store_true", help="overwrite a run with the same label")
    parser.add_argument("--no-activate", action="store_true", help="keep the previous run active")
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args()

    engine = create_engine(args.database_url or get_settings().database_url)
    with engine.connect() as connection:
        problem = schema_problem(connection)
    if problem:
        print(f"Error: {problem}")
        return 1
    try:
        report = import_run(
            engine, label=args.label, events_path=args.events, incidents_path=args.incidents,
            evidence_path=args.evidence, readings_path=args.readings, buildings_path=args.buildings,
            rules_path=args.rules, replace=args.replace, activate=not args.no_activate)
    except ImportCheckError as exc:
        print(exc)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1
    print(f"Run '{report.label}' imported (id {report.run_id}): {report.counts}")
    for warning in report.warnings:
        print("WARNING:", warning)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
