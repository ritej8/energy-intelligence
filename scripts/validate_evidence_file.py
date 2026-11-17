"""Validate every record of an evidence.jsonl file against the Evidence schema.

Usage (from anywhere):
    python scripts/validate_evidence_file.py path/to/evidence.jsonl
    python scripts/validate_evidence_file.py path/to/evidence.jsonl --examples 10

Prints the number of records, how many are invalid, the most frequent problems,
and a few examples with their line number and event_id. Exit code 0 when every
record is valid, 1 otherwise.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]      # the repository root (contains backend/)
sys.path.insert(0, str(ROOT))

from pydantic import ValidationError            # noqa: E402

from backend.llm.evidence_schema import Evidence  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path, help="evidence.jsonl file")
    parser.add_argument("--examples", type=int, default=5, help="how many invalid records to show")
    args = parser.parse_args()

    if not args.path.exists():
        sys.exit(f"File not found: {args.path}")

    total, invalid, problems, examples = 0, 0, Counter(), []
    with args.path.open(encoding="utf-8") as f:
        for line_number, line in enumerate(f, 1):
            if not line.strip():
                continue
            total += 1
            try:
                Evidence.model_validate_json(line)
            except ValidationError as exc:
                invalid += 1
                errors = exc.errors()
                for err in errors:
                    problems[f"{_where(err)}: {err['msg'][:90]}"] += 1
                if len(examples) < args.examples:
                    examples.append((line_number, _event_id(line), f"{_where(errors[0])} -> {errors[0]['msg']}"))
            except ValueError as exc:                    # the line is not even valid JSON
                invalid += 1
                problems[f"(line): {str(exc)[:90]}"] += 1
                if len(examples) < args.examples:
                    examples.append((line_number, None, f"(line) -> {str(exc)[:200]}"))

    print(f"{total} records, {invalid} invalid")
    if problems:
        print("\nMost frequent problems:")
        for text, count in problems.most_common(10):
            print(f"  {count:6d}  {text}")
        print("\nExamples:")
        for line_number, event_id, text in examples:
            print(f"  line {line_number} (event_id {event_id}): {text}")
    sys.exit(1 if invalid else 0)


def _where(err):
    return ".".join(str(part) for part in err["loc"]) or "(record)"


def _event_id(line):
    try:
        return json.loads(line).get("event_id")
    except (ValueError, AttributeError):
        return None


if __name__ == "__main__":
    main()
