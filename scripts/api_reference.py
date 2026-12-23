"""Write docs/API_REFERENCE.md from the application's own OpenAPI schema (so it can never be out of date).

    python scripts/api_reference.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.main import app  # noqa: E402

spec = app.openapi()
SCHEMAS = spec["components"]["schemas"]


def ref_name(ref: str) -> str:
    return ref.rsplit("/", 1)[-1]


def type_of(schema: dict) -> str:
    if "$ref" in schema:
        return ref_name(schema["$ref"])
    if "anyOf" in schema:
        parts = [type_of(s) for s in schema["anyOf"]]
        return " or ".join(p for p in parts if p != "null") + (" or null" if "null" in parts else "")
    if "enum" in schema:
        return " / ".join(f'"{v}"' if isinstance(v, str) else str(v) for v in schema["enum"])
    kind = schema.get("type", "any")
    if kind == "array":
        return f"{type_of(schema.get('items', {}))}[]"
    if kind == "object" and "additionalProperties" in schema:
        extra = schema["additionalProperties"]
        return "object" if extra is True or extra == {} else f"dict[str, {type_of(extra)}]"
    if schema.get("format") == "date-time":
        return "datetime (local time, no time zone)"
    return kind


def constraints(schema: dict) -> str:
    bits = []
    for key, label in (("minimum", ">="), ("maximum", "<="), ("exclusiveMinimum", ">"), ("minLength", "len >=")):
        if key in schema:
            bits.append(f"{label} {schema[key]}")
    return ", ".join(bits)


def fields(name: str) -> list[str]:
    schema = SCHEMAS.get(name, {})
    required = set(schema.get("required", []))
    return [f"`{field}`: {type_of(sub)}{'' if field in required else ' (optional)'}" for field, sub in schema.get("properties", {}).items()]


def response_schema(op: dict) -> tuple[str, str] | None:
    for code, response in op["responses"].items():
        if not code.startswith("2"):
            continue
        content = response.get("content", {}).get("application/json", {}).get("schema")
        if content:
            schema = ref_name(content["$ref"]) if "$ref" in content else type_of(content)
            return code, schema
    return None


def request_schema(op: dict) -> str | None:
    content = op.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema")
    if not content or "$ref" not in content:
        return None
    return ref_name(content["$ref"])


lines = ["# EnergyGuard API reference", "",
         "Generated from the application (`python scripts/api_reference.py`). Interactive version: `/docs`.", "",
         "- Every error has the same body: `{\"code\": str, \"message\": str, \"details\": [{\"field\", \"message\", \"type\"}] | null}`.",
         "- Timestamps are local site time, **without a time zone**; a value sent with `Z` or an offset is refused (422).",
         "- Phase 3 data endpoints read the **active pipeline run** and answer 503 `no_active_run` when none exists.",
         "- Replay endpoints select `source_run_id` explicitly and store outputs separately from historical tables.",
         "- Start/resume return 503 `replay_engine_unavailable` unless the worker holds its PostgreSQL advisory lock.",
         "- Pause/stop persist state transitions; an interrupted batch is discarded and resumes from the last committed timestamp.",
         "- Skipped measurements and invalid feature names are available from `GET /api/v1/simulations/{simulation_id}/skips`.",
         "- On completion, replay scores are grouped into events with the model threshold and source-run event gap; "
         "source-run category/priority rules are applied and overlapping events are grouped into site incidents.",
         "- Events or incidents touching a replay-period boundary are marked partial.",
         "- Simulation event categories are exposed on events; the current simulation incident schema has no category field.", ""]
for path, ops in sorted(spec["paths"].items()):
    for method, op in ops.items():
        lines += [f"## {method.upper()} `{path}`", "", (op.get("description") or op.get("summary") or "").strip(), ""]
        params = op.get("parameters", [])
        if params:
            lines += ["| parameter | in | type | default | constraints |", "|---|---|---|---|---|"]
            for p in params:
                sch = p["schema"]
                default = sch.get("default", "required" if p.get("required") else "-")
                lines.append(f"| `{p['name']}` | {p['in']} | {type_of(sch)} | {default} | {constraints(sch)} |")
            lines.append("")
        body = request_schema(op)
        if body:
            lines += [f"**Request body** → `{body}`", ""]
            for field in fields(body):
                lines.append(f"- {field}")
            lines.append("")
        success = response_schema(op)
        if success:
            success_code, schema = success
            base = schema.split("[")[0]
            lines += [f"**{success_code}** → `{schema}`", ""]
            if "[" in schema:
                lines.append(f"(`{base}` is a page: `items`, `total`, `page`, `page_size`)")
            for field in fields(base):
                lines.append(f"- {field}")
            lines.append("")
        codes = sorted(c for c in op["responses"] if not c.startswith("2"))
        if codes:
            lines += [f"Errors: {', '.join(codes)}", ""]
Path(ROOT / "docs").mkdir(exist_ok=True)
(ROOT / "docs" / "API_REFERENCE.md").write_text("\n".join(lines), encoding="utf-8")
print(f"{sum(len(o) for o in spec['paths'].values())} operations -> docs/API_REFERENCE.md")
