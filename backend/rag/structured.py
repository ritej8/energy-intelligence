"""Answers computed from the data (milestone 4.7): rankings, counts and the facts of one event or incident.

Every number in an answer is computed here from the events and incidents tables. No language model is
involved, so nothing can be invented. Only the operations written below exist (no free-form query).
"""

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

LEVELS = ("haute", "moyenne", "faible")
MAX_N = 50


class StructuredQueryError(ValueError):
    """The request cannot be computed (unknown metric, invalid parameter, missing data)."""


@dataclass
class StructuredAnswer:
    metric: str
    found: bool                                     # False when nothing matches (no such event, empty filter...)
    text: str                                       # the answer in words, built from the computed values
    table: list[dict] = field(default_factory=list)
    facts: dict = field(default_factory=dict)
    description: str = ""                           # what was computed, in one line


# ------------------------------------------------------------------ small helpers

def _py(value):
    """A plain Python value that json.dumps accepts (NaN and missing become None)."""
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, (pd.Timestamp, np.datetime64)):
        return pd.Timestamp(value).isoformat()
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return None if math.isnan(float(value)) else float(value)
    return str(value) if not isinstance(value, str) else value


def _id(value):
    """An identifier: 9.0 (a float column) becomes 9."""
    value = _py(value)
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _num(value, language: str) -> str:
    """A number as text: no useless .0, comma decimals in French, thousands separated."""
    if value is None:
        return "?"
    if isinstance(value, (float, np.floating)) and not float(value).is_integer():
        text = f"{float(value):.3f}".rstrip("0").rstrip(".")
        return text.replace(".", ",") if language == "fr" else text
    text = f"{int(value):,}"
    return text.replace(",", " ") if language == "fr" else text


def _when(value) -> str:
    return pd.Timestamp(value).strftime("%Y-%m-%d %H:%M")


def _check_language(language: str):
    if language not in ("fr", "en"):
        raise StructuredQueryError(f"Unsupported language: {language}. Supported languages: fr, en.")


def _check_n(n) -> int:
    if isinstance(n, bool) or not isinstance(n, (int, np.integer)) or not 1 <= n <= MAX_N:
        raise StructuredQueryError(f"n must be a whole number between 1 and {MAX_N}")
    return int(n)


def _check_priority(priority):
    if priority is not None and priority not in LEVELS:
        raise StructuredQueryError(f"unknown priority '{priority}' (expected one of {', '.join(LEVELS)})")
    return priority


class StructuredQueryService:
    def __init__(self, events: pd.DataFrame, incidents: pd.DataFrame | None = None):
        self.events = events
        self.incidents = incidents

    # -------------------------------------------------------------- guards

    @staticmethod
    def _require(frame, columns, name):
        if frame is None:
            raise StructuredQueryError(f"the {name} data is not available")
        missing = [c for c in columns if c not in frame.columns]
        if missing:
            raise StructuredQueryError(f"the {name} data lacks the column(s): {', '.join(missing)}")
        return frame

    # -------------------------------------------------------------- rankings and counts

    def top_buildings_by_events(self, n: int = 5, priority: str | None = None, site_id: int | None = None,
                                language: str = "fr") -> StructuredAnswer:
        _check_language(language)
        n, priority = _check_n(n), _check_priority(priority)
        df = self._require(self.events, ["building_id"], "events")
        if priority is not None:
            df = self._require(df, ["priority"], "events")
            df = df[df["priority"] == priority]
        if site_id is not None:
            df = self._require(df, ["site_id"], "events")
            df = df[df["site_id"] == site_id]

        description = "events counted per building" + (f", priority {priority}" if priority else "") + \
                      (f", site {site_id}" if site_id is not None else "")
        if df.empty:
            text = "Aucun événement ne correspond à ce filtre." if language == "fr" else "No event matches this filter."
            return StructuredAnswer("top_buildings", False, text, description=description)

        counts = df.groupby("building_id").size().rename("events").reset_index()
        counts = counts.sort_values(["events", "building_id"], ascending=[False, True]).head(n)
        table = [{"rank": rank, "building_id": _id(row.building_id), "events": int(row.events)}
                 for rank, row in enumerate(counts.itertuples(index=False), start=1)]
        listing = ", ".join(f"{r['building_id']} ({_num(r['events'], language)})" for r in table)
        if language == "fr":
            scope = (f" de priorité {priority}" if priority else "") + (f" sur le site {site_id}" if site_id is not None else "")
            text = f"Bâtiments avec le plus d'événements{scope} : {listing}."
        else:
            scope = (f" of priority {priority}" if priority else "") + (f" on site {site_id}" if site_id is not None else "")
            text = f"Buildings with the most events{scope}: {listing}."
        return StructuredAnswer("top_buildings", True, text, table=table, description=description)

    def count_events_by_priority(self, priority: str | None = None, language: str = "fr") -> StructuredAnswer:
        _check_language(language)
        priority = _check_priority(priority)
        df = self._require(self.events, ["priority"], "events")
        counts = df["priority"].value_counts()
        table = [{"priority": level, "events": int(counts.get(level, 0))} for level in LEVELS]
        total = int(sum(row["events"] for row in table))
        listing = ", ".join(f"{r['priority']} {_num(r['events'], language)}" for r in table)
        if language == "fr":
            text = f"Répartition des événements par priorité : {listing} (total {_num(total, language)})."
            if priority:
                text = f"Priorité {priority} : {_num(counts.get(priority, 0), language)} événements sur {_num(total, language)}. " + text
        else:
            text = f"Events by priority: {listing} (total {_num(total, language)})."
            if priority:
                text = f"Priority {priority}: {_num(counts.get(priority, 0), language)} events out of {_num(total, language)}. " + text
        return StructuredAnswer("count_by_priority", total > 0, text, table=table,
                                facts={"total": total}, description="events counted per priority level")

    def incidents_by_site(self, n: int = 5, language: str = "fr") -> StructuredAnswer:
        _check_language(language)
        n = _check_n(n)
        df = self._require(self.incidents, ["incident_id", "site_id"], "incidents")
        if df.empty:
            text = "Aucun incident dans les données." if language == "fr" else "No incident in the data."
            return StructuredAnswer("incidents_by_site", False, text, description="incidents counted per site")
        grouped = df.groupby("site_id").agg(incidents=("incident_id", "nunique")).reset_index()
        if "n_buildings" in df.columns:
            grouped = grouped.merge(df.groupby("site_id")["n_buildings"].max().rename("max_buildings").reset_index(), on="site_id")
        grouped = grouped.sort_values(["incidents", "site_id"], ascending=[False, True]).head(n)
        table = []
        for rank, row in enumerate(grouped.to_dict("records"), start=1):
            entry = {"rank": rank, "site_id": _id(row["site_id"]), "incidents": int(row["incidents"])}
            if "max_buildings" in row:
                entry["max_buildings"] = int(row["max_buildings"])
            table.append(entry)
        listing = ", ".join(f"{r['site_id']} ({_num(r['incidents'], language)})" for r in table)
        text = (f"Sites avec le plus d'incidents : {listing}." if language == "fr"
                else f"Sites with the most incidents: {listing}.")
        return StructuredAnswer("incidents_by_site", True, text, table=table, description="incidents counted per site")

    # -------------------------------------------------------------- one event, one incident

    def event_facts(self, event_id: int, language: str = "fr") -> StructuredAnswer:
        _check_language(language)
        df = self._require(self.events, ["event_id"], "events")
        rows = df[df["event_id"] == event_id]
        description = f"facts of event {event_id}, read from the events table"
        if rows.empty:
            text = f"Aucun événement n°{event_id} dans les données." if language == "fr" else f"No event {event_id} in the data."
            return StructuredAnswer("event_facts", False, text, description=description)
        row = rows.iloc[0]

        def get(name):
            return row[name] if name in row.index else None

        facts = {"event_id": _id(get("event_id")), "building_id": _id(get("building_id")), "site_id": _id(get("site_id")),
                 "start": _py(get("start")), "end": _py(get("end")), "duration_hours": _py(get("duration_hours")),
                 "shape": _py(get("cat_forme")), "duration": _py(get("cat_duree")), "scope": _py(get("cat_portee")),
                 "moment": _py(get("cat_moment")), "constant_reading": _py(get("flat_reading")),
                 "priority": _py(get("priority")), "priority_points": _py(get("priority_points")),
                 "max_score": _py(get("max_score")), "incident_id": _id(get("incident_id"))}
        facts = {k: v for k, v in facts.items() if v is not None}

        fr = language == "fr"
        parts = [f"Événement {facts['event_id']}" if fr else f"Event {facts['event_id']}"]
        if "building_id" in facts:
            where = f"bâtiment {facts['building_id']}" if fr else f"building {facts['building_id']}"
            if "site_id" in facts:
                where += f" (site {facts['site_id']})" if fr else f" (site {facts['site_id']})"
            parts[0] += f" : {where}"
        if "start" in facts and "end" in facts:
            span = (f"Période : du {_when(facts['start'])} au {_when(facts['end'])}" if fr
                    else f"Period: from {_when(facts['start'])} to {_when(facts['end'])}")
            if "duration_hours" in facts:
                span += f" ({_num(facts['duration_hours'], language)} {'heures' if fr else 'hours'})"
            parts.append(span)
        labels = [facts[k] for k in ("shape", "duration", "scope", "moment") if k in facts]
        if labels:
            parts.append(("Catégorie : " if fr else "Category: ") + ", ".join(labels))
        if facts.get("constant_reading"):
            parts.append("Lecture constante" if fr else "Constant reading")
        if "priority" in facts:
            points = f" ({_num(facts['priority_points'], language)} points)" if "priority_points" in facts else ""
            parts.append((f"Priorité {facts['priority']}" if fr else f"Priority {facts['priority']}") + points)
        if "max_score" in facts:
            parts.append(("Score maximal " if fr else "Maximum score ") + _num(facts["max_score"], language))
        if "incident_id" in facts:
            parts.append(f"Incident n°{facts['incident_id']}" if fr else f"Incident {facts['incident_id']}")
        return StructuredAnswer("event_facts", True, ". ".join(parts) + ".", facts=facts, description=description)

    def incident_facts(self, incident_id: int, language: str = "fr") -> StructuredAnswer:
        _check_language(language)
        df = self._require(self.incidents, ["incident_id"], "incidents")
        rows = df[df["incident_id"] == incident_id]
        description = f"facts of incident {incident_id}, read from the incidents table"
        if rows.empty:
            text = f"Aucun incident n°{incident_id} dans les données." if language == "fr" else f"No incident {incident_id} in the data."
            return StructuredAnswer("incident_facts", False, text, description=description)
        row = rows.iloc[0]

        def get(name):
            return row[name] if name in row.index else None

        facts = {"incident_id": _id(get("incident_id")), "site_id": _id(get("site_id")), "start": _py(get("start")),
                 "end": _py(get("end")), "duration_hours": _py(get("duration_hours")), "n_events": _py(get("n_events")),
                 "n_buildings": _py(get("n_buildings")), "priority": _py(get("priority")),
                 "priority_points": _py(get("priority_points")), "main_category": _py(get("main_category")),
                 "max_score": _py(get("max_score")), "site_share_affected": _py(get("site_share_affected"))}
        facts = {k: v for k, v in facts.items() if v is not None}

        fr = language == "fr"
        parts = [f"Incident {facts['incident_id']}" if fr else f"Incident {facts['incident_id']}"]
        if "site_id" in facts:
            parts[0] += f" : site {facts['site_id']}"
        if "start" in facts and "end" in facts:
            span = (f"Période : du {_when(facts['start'])} au {_when(facts['end'])}" if fr
                    else f"Period: from {_when(facts['start'])} to {_when(facts['end'])}")
            if "duration_hours" in facts:
                span += f" ({_num(facts['duration_hours'], language)} {'heures' if fr else 'hours'})"
            parts.append(span)
        if "n_events" in facts and "n_buildings" in facts:
            parts.append(f"{_num(facts['n_events'], language)} événements dans {_num(facts['n_buildings'], language)} bâtiment(s)" if fr
                         else f"{_num(facts['n_events'], language)} events in {_num(facts['n_buildings'], language)} building(s)")
        if "site_share_affected" in facts:
            parts.append(("Part du site touchée : " if fr else "Share of the site affected: ")
                         + _num(round(facts["site_share_affected"] * 100, 1), language) + " %")
        if "priority" in facts:
            parts.append(f"Priorité {facts['priority']}" if fr else f"Priority {facts['priority']}")
        if "main_category" in facts:
            parts.append(("Événement principal : " if fr else "Main event: ") + str(facts["main_category"]))
        return StructuredAnswer("incident_facts", True, ". ".join(parts) + ".", facts=facts, description=description)

    # -------------------------------------------------------------- dispatcher used by the router

    def answer(self, params: dict, language: str = "fr") -> StructuredAnswer:
        """Run the operation named by params["metric"] (the router builds these params)."""
        metric = params.get("metric")
        if metric == "top_buildings":
            return self.top_buildings_by_events(params.get("n", 5), params.get("priority"), params.get("site_id"), language)
        if metric == "count_by_priority":
            return self.count_events_by_priority(params.get("priority"), language)
        if metric == "incidents_by_site":
            return self.incidents_by_site(params.get("n", 5), language)
        if metric == "event_facts":
            return self.event_facts(params["event_id"], language)
        if metric == "incident_facts":
            return self.incident_facts(params["incident_id"], language)
        raise StructuredQueryError(f"unknown metric: {metric!r}")
