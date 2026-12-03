"""Write the priority and category rules of the notebook code to a JSON file for the import.

    python scripts/export_rules.py data/phase3/rules.json
"""

import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from categories import CategoryRules   # noqa: E402
from priority import PriorityRules     # noqa: E402


def main(target: str) -> None:
    rules = {"priority": asdict(PriorityRules()), "categories": asdict(CategoryRules())}
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    Path(target).write_text(json.dumps(rules, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rules written to {target}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "rules.json")
