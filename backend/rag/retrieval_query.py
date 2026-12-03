"""Turn an evidence record into a search query (English: the corpus is in English)."""

SHAPE_TERMS = {
    "arrêt complet": "complete shutdown, zero consumption, meter reading drops to zero",
    "chute profonde": "sharp drop in consumption, equipment switched off, sudden loss of load",
    "baisse partielle": "partial drop in consumption, reduced load, equipment partly off",
    "pic": "consumption peak, unexpected high load, equipment running outside schedule",
    "écart modéré": "moderate deviation from the usual consumption pattern",
    "indéterminée": "consumption anomaly with no reference available",
}
DURATION_TERMS = {
    "ponctuelle": "short isolated one hour event",
    "courte": "short event lasting a few hours",
    "soutenue": "sustained event lasting many hours",
}
SCOPE_TERMS = {
    "propre au bâtiment": "single building, local equipment or local meter",
    "plusieurs bâtiments": "several buildings at the same time, shared systems",
    "majorité du site": "site-wide event, most buildings of a site at the same time, shared power supply or shared data collection",
}
MOMENT_TERMS = {
    "nuit": "consumption at night, outside occupied hours, scheduling and setback",
    "week-end": "consumption during the weekend, outside occupied hours, scheduling and setback",
    "journée de semaine": "weekday occupied hours operation",
    "sur plusieurs jours": "event lasting several days",
}
CONSTANT_TERMS = "constant frozen meter readings, repeated value, data quality, meter communication failure"
ALWAYS = "investigation checklist, what to check, operator"


def build_retrieval_query(evidence: dict) -> str:
    """Deterministic query built from the labels of the evidence record (never from numbers or names).

    Raises ValueError for a label it does not know, so a new label cannot be silently ignored.
    """
    category = evidence["category"]
    parts = []
    for field_name, table in (("shape", SHAPE_TERMS), ("duration", DURATION_TERMS),
                              ("scope", SCOPE_TERMS), ("moment", MOMENT_TERMS)):
        label = category.get(field_name)
        if label not in table:
            raise ValueError(f"unknown {field_name} label: {label!r}")
        parts.append(table[label])
    if category.get("constant_reading"):
        parts.append(CONSTANT_TERMS)
    parts.append(ALWAYS)
    return "; ".join(parts)
