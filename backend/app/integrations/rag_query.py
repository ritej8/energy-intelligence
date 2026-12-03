"""Turn an evidence record into a search query for the technical corpus (English documents).

The query describes what the data shows, never a cause: the corpus supplies possibilities to check.
These are first versions, one per scenario evaluated in Phase 4 plus two generic ones; tune them with
scripts/test_retrieval.py. The "site_wide_drop" text is the one already used in that script.
"""

from dataclasses import dataclass

SCENARIOS = {
    "flat_reading": (
        "Electricity meter readings stuck at a constant value for several hours. Frozen or flatlined "
        "meter data, stuck meter, meter malfunction, data logger or communication failure repeating the "
        "last value, metering data quality validation, stale data."),
    "site_wide_drop": (
        "Advanced metering infrastructure (AMI) communication outage affecting multiple electricity meters "
        "simultaneously. Common network failure, meter data collection system outage, head-end system "
        "failure, gateway failure, communication concentrator failure, loss of communication with multiple "
        "meters, centralized meter data acquisition interruption."),
    "after_hours_consumption": (
        "Unexpectedly high electricity consumption outside occupied hours, at night or during the weekend. "
        "Equipment left running, operating schedules not followed, HVAC schedule override, high baseload "
        "when the building is unoccupied, retro-commissioning and scheduling of air handling units."),
    "single_building_drop": (
        "Sudden drop or loss of electricity consumption at a single building meter. Meter or communication "
        "fault, equipment shutdown, missing or invalid metering data, metering data quality, measurement "
        "and verification of energy use."),
    "generic_deviation": (
        "Building electricity consumption deviating from its usual weekly pattern. Fault detection and "
        "diagnostics from building energy data, data-driven anomaly detection, operations and maintenance "
        "practices, retro-commissioning."),
}

_DROPS = ("arrêt complet", "chute profonde", "baisse partielle")
_SITE_SCOPES = ("majorité du site", "plusieurs bâtiments")
_OFF_HOURS = ("nuit", "week-end")


@dataclass(frozen=True)
class RetrievalQuery:
    scenario: str
    text: str


def build_retrieval_query(evidence: dict) -> RetrievalQuery:
    category = evidence.get("category") or {}
    shape, scope, moment = category.get("shape"), category.get("scope"), category.get("moment")
    if category.get("constant_reading") is True:
        scenario = "flat_reading"
    elif scope in _SITE_SCOPES and shape in _DROPS[:2]:
        scenario = "site_wide_drop"
    elif shape == "pic" and moment in _OFF_HOURS:
        scenario = "after_hours_consumption"
    elif shape in _DROPS:
        scenario = "single_building_drop"
    else:
        scenario = "generic_deviation"
    return RetrievalQuery(scenario=scenario, text=SCENARIOS[scenario])
