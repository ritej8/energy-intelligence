"""Decide where a question goes (milestone 4.7).

Questions about the DATA (rankings, counts, one event, one incident) go to computed answers, where no
language model writes a number. Every other question is a knowledge question and goes to the RAG.
The rules are deliberately simple, written as regular expressions, and tested on a table of questions.
"""

import re
from dataclasses import dataclass, field
from enum import Enum


class Intent(Enum):
    STRUCTURED = "structured"      # ranking or count, computed from the events and incidents tables
    EVENT = "event"                # one event, read from the events table
    INCIDENT = "incident"          # one incident, read from the incidents table
    KNOWLEDGE = "knowledge"        # general question: retrieval + grounded answer


@dataclass(frozen=True)
class RoutedQuestion:
    intent: Intent
    params: dict = field(default_factory=dict)


FLAGS = re.IGNORECASE
NUMBERING = r"(?:n\s*[°º]\s*|no\.?\s*|#\s*|numéro\s*|number\s*)?"
EVENT_ID = re.compile(rf"\b(?:événement|evenement|évènement|event|alerte|alert)\s*{NUMBERING}(\d+)\b", FLAGS)
INCIDENT_ID = re.compile(rf"\bincident\s*{NUMBERING}(\d+)\b", FLAGS)

RANKING = re.compile(r"\b(le plus|les plus|plus d['’]|plus de|most|top\s*\d*|classement|ranking|highest|le pire|worst)\b", FLAGS)
DATA_NOUNS = re.compile(r"(anomalies?|événements?|evenements?|évènements?|alertes?|incidents?|events?|alerts?)", FLAGS)
BUILDING = re.compile(r"\b(bâtiments?|batiments?|buildings?)\b", FLAGS)
SITE = re.compile(r"\bsites?\b", FLAGS)
INCIDENT_WORD = re.compile(r"\bincidents?\b", FLAGS)
PER_SITE = re.compile(r"\b(par site|per site|by site|chaque site|each site)\b", FLAGS)
PRIORITY_WORD = re.compile(r"\b(priorité|priorite|priority)\b", FLAGS)
COUNT_WORDS = re.compile(r"\b(combien|nombre|répartition|repartition|distribution|how many|count)\b", FLAGS)

PRIORITY_VALUES = (
    (re.compile(r"\b(haute|élevée|elevee|high)\b", FLAGS), "haute"),
    (re.compile(r"\b(moyenne|medium)\b", FLAGS), "moyenne"),
    (re.compile(r"\b(faible|low)\b", FLAGS), "faible"),
)
TOP_N = [re.compile(r"\btop\s*(\d+)\b", FLAGS), re.compile(r"\b(\d+)\s+(?:premiers?|bâtiments?|batiments?|buildings?|sites?)\b", FLAGS),
         re.compile(r"\bles\s+(\d+)\b", FLAGS)]
SITE_ID = re.compile(rf"\bsite\s*{NUMBERING}(\d+)\b", FLAGS)


def _metric(question: str) -> str | None:
    if INCIDENT_WORD.search(question) and SITE.search(question) and (RANKING.search(question) or PER_SITE.search(question)):
        return "incidents_by_site"
    if PRIORITY_WORD.search(question) and COUNT_WORDS.search(question):
        return "count_by_priority"
    if BUILDING.search(question) and RANKING.search(question) and DATA_NOUNS.search(question):
        return "top_buildings"
    return None


def _priority(question: str) -> str | None:
    for pattern, value in PRIORITY_VALUES:
        if pattern.search(question):
            return value
    return None


def route(question: str) -> RoutedQuestion:
    """Where should this question go, and with which parameters?

    1. a numbered event ("événement 1227", "event 2")      -> EVENT
    2. a numbered incident ("incident 872")                 -> INCIDENT
    3. a ranking or a count over the data                   -> STRUCTURED
    4. anything else                                        -> KNOWLEDGE (never a computed answer)
    """
    question = (question or "").strip()
    if not question:
        raise ValueError("the question is empty")

    event = EVENT_ID.search(question)
    if event:
        return RoutedQuestion(Intent.EVENT, {"metric": "event_facts", "event_id": int(event.group(1))})
    incident = INCIDENT_ID.search(question)
    if incident:
        return RoutedQuestion(Intent.INCIDENT, {"metric": "incident_facts", "incident_id": int(incident.group(1))})

    metric = _metric(question)
    if metric is None:
        return RoutedQuestion(Intent.KNOWLEDGE)

    params: dict = {"metric": metric}
    priority = _priority(question)
    if priority and metric in ("top_buildings", "count_by_priority"):
        params["priority"] = priority
    if metric in ("top_buildings", "incidents_by_site"):
        for pattern in TOP_N:
            match = pattern.search(question)
            if match:
                params["n"] = int(match.group(1))
                break
    if metric == "top_buildings":
        site = SITE_ID.search(question)
        if site:
            params["site_id"] = int(site.group(1))
    return RoutedQuestion(Intent.STRUCTURED, params)
