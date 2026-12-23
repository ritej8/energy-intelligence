"""Genere frontend/src/app/core/models/api.models.ts a partir du schema OpenAPI de l'API.

    python scripts/generate_ts_models.py

Les interfaces TypeScript refletent ainsi exactement les reponses du backend : si l'API change, on regenere le
fichier et le compilateur TypeScript montre ce qui doit etre adapte dans l'interface.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.main import app  # noqa: E402

TARGET = ROOT / "frontend" / "src" / "app" / "core" / "models" / "api.models.ts"
spec = app.openapi()
schemas = spec["components"]["schemas"]
SKIP = {"HTTPValidationError", "ValidationError"}
REQUEST_MODELS = {
    body["content"]["application/json"]["schema"]["$ref"].rsplit("/", 1)[-1]
    for path in spec["paths"].values()
    for operation in path.values()
    if "requestBody" in operation
    for body in [operation["requestBody"]]
    if "application/json" in body.get("content", {})
    and "$ref" in body["content"]["application/json"].get("schema", {})
}


def ts_name(name: str) -> str:
    match = re.fullmatch(r"Page_(\w+?)_", name)
    return f"Page<{match.group(1)}>" if match else name


def ts_type(schema: dict) -> str:
    if "$ref" in schema:
        return ts_name(schema["$ref"].rsplit("/", 1)[-1])
    if "anyOf" in schema:
        parts = [ts_type(s) for s in schema["anyOf"]]
        return " | ".join(dict.fromkeys(parts))
    if "enum" in schema:
        return " | ".join(f"'{v}'" if isinstance(v, str) else str(v) for v in schema["enum"])
    if "const" in schema:
        value = schema["const"]
        return f"'{value}'" if isinstance(value, str) else str(value)
    kind = schema.get("type")
    if kind in ("integer", "number"):
        return "number"
    if kind == "string":
        return "string"
    if kind == "boolean":
        return "boolean"
    if kind == "null":
        return "null"
    if kind == "array":
        inner = ts_type(schema.get("items", {}))
        return f"({inner})[]" if "|" in inner else f"{inner}[]"
    if kind == "object" or "additionalProperties" in schema:
        extra = schema.get("additionalProperties")
        if isinstance(extra, dict) and extra:
            return f"Record<string, {ts_type(extra)}>"
        return "Record<string, unknown>"
    return "unknown"


lines = ["// FICHIER GENERE par scripts/generate_ts_models.py a partir de /openapi.json : ne pas modifier a la main.",
         "// Les dates (string) sont en heure locale du site, SANS fuseau horaire (ex. 2016-02-24T02:00:00).", "",
         "export interface Page<T> {", "  items: T[];", "  total: number;", "  page: number;", "  page_size: number;", "}", ""]
for name, schema in sorted(schemas.items()):
    if name in SKIP or name.startswith("Page_") or schema.get("type") != "object":
        continue
    # FastAPI serialise TOUS les champs d'un modele de reponse, y compris ceux qui ont une valeur par defaut cote Python
    # (listes vides, null) : dans les reponses ils sont toujours presents, donc jamais optionnels en TypeScript.
    lines.append(f"export interface {name} {{")
    required = set(schema.get("required", [])) if name in REQUEST_MODELS else set(schema.get("properties", {}))
    for field, sub in schema.get("properties", {}).items():
        doc = sub.get("description")
        if doc:
            lines.append(f"  /** {doc.strip()} */")
        optional = "?" if field not in required else ""
        lines.append(f"  {field}{optional}: {ts_type(sub)};")
    lines += ["}", ""]
# Liste des champs de chaque interface : le test de contrat (frontend/src/app/contract) compare les reponses REELLES de l'API a ces listes.
lines += ["/** Champs de chaque interface (pour le test de contrat contre l'API reelle). */", "export const MODEL_KEYS: Record<string, readonly string[]> = {"]
for name, schema in sorted(schemas.items()):
    if name in SKIP or name.startswith("Page_") or schema.get("type") != "object":
        continue
    lines.append(f"  {name}: [{', '.join(repr(k).replace(chr(39), chr(34)) for k in schema.get('properties', {}))}],")
lines += ["};", ""]
TARGET.parent.mkdir(parents=True, exist_ok=True)
TARGET.write_text("\n".join(lines), encoding="utf-8")
print(f"{TARGET.relative_to(ROOT)} : {sum(1 for l in lines if l.startswith('export interface'))} interfaces")
