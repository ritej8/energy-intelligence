import pytest

from backend.rag.router import Intent, route

EVENT = Intent.EVENT
INCIDENT = Intent.INCIDENT
STRUCTURED = Intent.STRUCTURED
KNOWLEDGE = Intent.KNOWLEDGE

DATA_QUESTIONS = [
    # (question, intent, expected params)
    ("Explique l'événement 1227", EVENT, {"metric": "event_facts", "event_id": 1227}),
    ("Pourquoi l'événement n°2 a-t-il été signalé ?", EVENT, {"metric": "event_facts", "event_id": 2}),
    ("Why was event 872 flagged?", EVENT, {"metric": "event_facts", "event_id": 872}),
    ("Détails de l'alerte #15", EVENT, {"metric": "event_facts", "event_id": 15}),
    ("show event no 7", EVENT, {"metric": "event_facts", "event_id": 7}),
    ("Que s'est-il passé dans l'incident 872 ?", INCIDENT, {"metric": "incident_facts", "incident_id": 872}),
    ("Show incident #13", INCIDENT, {"metric": "incident_facts", "incident_id": 13}),
    ("incident n° 4 ?", INCIDENT, {"metric": "incident_facts", "incident_id": 4}),
    ("Quels bâtiments ont le plus d'anomalies ?", STRUCTURED, {"metric": "top_buildings"}),
    ("Which buildings have the most events?", STRUCTURED, {"metric": "top_buildings"}),
    ("Top 5 des bâtiments avec le plus d'événements", STRUCTURED, {"metric": "top_buildings", "n": 5}),
    ("Quels sont les 3 bâtiments avec le plus d'alertes de priorité haute ?", STRUCTURED,
     {"metric": "top_buildings", "n": 3, "priority": "haute"}),
    ("Which buildings have the most high priority events on site 9?", STRUCTURED,
     {"metric": "top_buildings", "priority": "haute", "site_id": 9}),
    ("Classement des bâtiments par nombre d'incidents", STRUCTURED, {"metric": "top_buildings"}),
    ("Combien d'événements par priorité ?", STRUCTURED, {"metric": "count_by_priority"}),
    ("Quelle est la répartition des événements par priorité ?", STRUCTURED, {"metric": "count_by_priority"}),
    ("How many high priority events are there?", STRUCTURED, {"metric": "count_by_priority", "priority": "haute"}),
    ("Combien d'événements de priorité faible ?", STRUCTURED, {"metric": "count_by_priority", "priority": "faible"}),
    ("Quels sites ont le plus d'incidents ?", STRUCTURED, {"metric": "incidents_by_site"}),
    ("Incidents per site", STRUCTURED, {"metric": "incidents_by_site"}),
    ("Which site has the most incidents? top 3", STRUCTURED, {"metric": "incidents_by_site", "n": 3}),
]

KNOWLEDGE_QUESTIONS = [
    "Quels contrôles faire pour un bâtiment dont la consommation s'arrête ?",
    "What should an operator check when a meter reports the same value for hours?",
    "Pourquoi la consommation de nuit augmente-t-elle ?",
    "How can missing meter data be detected?",
    "Qu'est-ce qu'un système de gestion de l'énergie ?",
    "Quel est le meilleur horaire de réduit nocturne pour un bâtiment de bureaux ?",
    "Comment réduire le plus rapidement la consommation d'un bâtiment ?",
    "Quels événements doivent être vérifiés en premier dans un bâtiment ?",
    "How many hours of setback are recommended for offices?",
    "What is the priority of maintenance tasks?",
    "Que vérifier pour un événement comme un arrêt complet de plusieurs bâtiments ?",
]


@pytest.mark.parametrize("question,intent,params", DATA_QUESTIONS)
def test_data_questions_are_routed_with_their_parameters(question, intent, params):
    routed = route(question)

    assert routed.intent is intent
    assert routed.params == params


@pytest.mark.parametrize("question", KNOWLEDGE_QUESTIONS)
def test_general_questions_never_become_computed_answers(question):
    routed = route(question)

    assert routed.intent is KNOWLEDGE
    assert routed.params == {}


def test_routing_accuracy_on_the_whole_table():
    cases = [(q, i) for q, i, _ in DATA_QUESTIONS] + [(q, KNOWLEDGE) for q in KNOWLEDGE_QUESTIONS]

    correct = sum(route(q).intent is i for q, i in cases)

    assert correct / len(cases) == 1.0


def test_case_and_spacing_do_not_matter():
    assert route("  EXPLIQUE L'ÉVÉNEMENT   1227  ").params["event_id"] == 1227
    assert route("which BUILDINGS have the MOST events").intent is STRUCTURED


def test_an_empty_question_is_refused():
    for question in ("", "   ", None):
        with pytest.raises(ValueError):
            route(question)


def test_an_event_number_wins_over_a_ranking_word():
    routed = route("Quels bâtiments ont le plus d'anomalies dans l'événement 5 ?")

    assert routed.intent is EVENT and routed.params["event_id"] == 5
