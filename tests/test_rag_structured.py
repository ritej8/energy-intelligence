import json

import numpy as np
import pandas as pd
import pytest

from backend.rag.structured import StructuredQueryError, StructuredQueryService

T0 = pd.Timestamp("2016-01-20 03:00")


def make_events():
    """10 events written by hand, so every expected value below can be checked on paper.

    building 10: 4 events (2 haute, 1 moyenne, 1 faible)   building 20: 3 events (1 haute, 2 faible)
    building 30: 2 events (haute, haute)                    building 40: 1 event (moyenne)
    """
    rows = [  # event_id, building, site, priority
        (1, 10, 9.0, "haute"), (2, 10, 9.0, "haute"), (3, 10, 9.0, "moyenne"), (4, 10, 9.0, "faible"),
        (5, 20, 9.0, "haute"), (6, 20, 9.0, "faible"), (7, 20, 9.0, "faible"),
        (8, 30, 14.0, "haute"), (9, 30, 14.0, "haute"),
        (10, 40, 14.0, "moyenne"),
    ]
    frame = pd.DataFrame(rows, columns=["event_id", "building_id", "site_id", "priority"])
    frame["start"] = [T0 + pd.Timedelta(hours=i) for i in range(len(frame))]
    frame["end"] = frame["start"] + pd.Timedelta(hours=7)
    frame["duration_hours"] = 8.0
    frame["cat_forme"], frame["cat_duree"] = "arrêt complet", "soutenue"
    frame["cat_portee"], frame["cat_moment"] = "majorité du site", "nuit"
    frame["flat_reading"] = [True] + [False] * 9
    frame["priority_points"] = frame["priority"].map({"haute": 8, "moyenne": 4, "faible": 1})
    frame["max_score"] = 0.987
    frame["incident_id"] = [872, 872, 873, 874, 872, 875, 875, 880, 880, 881]
    return frame


def make_incidents():
    return pd.DataFrame({
        "incident_id": [872, 873, 874, 875, 880, 881], "site_id": [9.0, 9.0, 9.0, 9.0, 14.0, 14.0],
        "start": [T0] * 6, "end": [T0 + pd.Timedelta(hours=9)] * 6, "duration_hours": [10.0, 1.0, 1.0, 2.0, 5.0, 1.0],
        "n_events": [3, 1, 1, 2, 2, 1], "n_buildings": [2, 1, 1, 1, 1, 1],
        "priority": ["haute", "moyenne", "faible", "faible", "haute", "moyenne"],
        "priority_points": [8, 4, 1, 1, 8, 4], "main_category": ["arrêt complet · soutenue"] * 6,
        "max_score": [0.99] * 6, "site_share_affected": [0.929, 0.1, 0.1, 0.1, 0.5, 0.1]})


@pytest.fixture
def service():
    return StructuredQueryService(make_events(), make_incidents())


# ------------------------------------------------------------------ rankings

def test_buildings_are_ranked_by_number_of_events(service):
    answer = service.top_buildings_by_events(n=3)

    assert answer.found
    assert [(r["rank"], r["building_id"], r["events"]) for r in answer.table] == [(1, 10, 4), (2, 20, 3), (3, 30, 2)]


def test_ties_are_broken_by_building_id(service):
    events = make_events()
    events.loc[events["building_id"] == 40, "building_id"] = 20            # building 20 now has 4 events like building 10

    answer = StructuredQueryService(events).top_buildings_by_events(n=2)

    assert [r["building_id"] for r in answer.table] == [10, 20]            # same count, smaller id first


def test_priority_and_site_filters(service):
    haute = service.top_buildings_by_events(n=5, priority="haute")
    site14 = service.top_buildings_by_events(n=5, site_id=14)

    assert [(r["building_id"], r["events"]) for r in haute.table] == [(10, 2), (30, 2), (20, 1)]
    assert [(r["building_id"], r["events"]) for r in site14.table] == [(30, 2), (40, 1)]
    assert "priorité haute" in haute.text and "site 14" in site14.text


def test_an_empty_filter_is_reported_not_invented(service):
    answer = service.top_buildings_by_events(n=5, site_id=99)

    assert not answer.found and answer.table == []
    assert "Aucun événement" in answer.text


def test_text_contains_exactly_the_computed_numbers(service):
    answer = service.top_buildings_by_events(n=2)

    assert answer.text == "Bâtiments avec le plus d'événements : 10 (4), 20 (3)."


def test_english_text(service):
    answer = service.top_buildings_by_events(n=2, priority="haute", language="en")

    assert answer.text == "Buildings with the most events of priority haute: 10 (2), 30 (2)."


@pytest.mark.parametrize("n", [0, -1, 51, 2.5, "3", True, None])
def test_invalid_n_is_refused(service, n):
    with pytest.raises(StructuredQueryError):
        service.top_buildings_by_events(n=n)


def test_unknown_priority_and_language_are_refused(service):
    with pytest.raises(StructuredQueryError, match="priority"):
        service.top_buildings_by_events(priority="urgent")
    with pytest.raises(StructuredQueryError, match="language"):
        service.top_buildings_by_events(language="de")


def test_matches_an_independent_pandas_computation_on_random_data():
    rng = np.random.default_rng(7)
    events = pd.DataFrame({"building_id": rng.integers(1, 40, 600), "site_id": rng.integers(1, 5, 600).astype(float),
                           "priority": rng.choice(["haute", "moyenne", "faible"], 600)})
    service = StructuredQueryService(events)

    for priority, site in [(None, None), ("haute", None), ("faible", 2), (None, 3)]:
        subset = events
        if priority:
            subset = subset[subset["priority"] == priority]
        if site:
            subset = subset[subset["site_id"] == site]
        expected = sorted(subset["building_id"].value_counts().items(), key=lambda kv: (-kv[1], kv[0]))[:7]

        got = service.top_buildings_by_events(n=7, priority=priority, site_id=site).table

        assert [(r["building_id"], r["events"]) for r in got] == [(int(b), int(c)) for b, c in expected]


# ------------------------------------------------------------------ counts

def test_counts_by_priority_include_every_level_and_the_total(service):
    answer = service.count_events_by_priority()

    assert answer.table == [{"priority": "haute", "events": 5}, {"priority": "moyenne", "events": 2},
                            {"priority": "faible", "events": 3}]
    assert answer.facts["total"] == 10
    assert answer.text == "Répartition des événements par priorité : haute 5, moyenne 2, faible 3 (total 10)."


def test_a_missing_priority_level_counts_zero():
    events = make_events()
    events = events[events["priority"] != "moyenne"]

    table = StructuredQueryService(events).count_events_by_priority().table

    assert {r["priority"]: r["events"] for r in table} == {"haute": 5, "moyenne": 0, "faible": 3}


def test_the_requested_priority_is_highlighted(service):
    answer = service.count_events_by_priority(priority="faible")

    assert answer.text.startswith("Priorité faible : 3 événements sur 10.")


def test_thousands_are_separated_in_french_and_english():
    events = pd.DataFrame({"priority": ["haute"] * 1066 + ["moyenne"] * 701 + ["faible"] * 957})
    service = StructuredQueryService(events)

    assert "haute 1 066, moyenne 701, faible 957 (total 2 724)" in service.count_events_by_priority().text
    assert "haute 1,066" in service.count_events_by_priority(language="en").text


# ------------------------------------------------------------------ incidents

def test_incidents_by_site(service):
    answer = service.incidents_by_site(n=5)

    assert answer.table == [{"rank": 1, "site_id": 9, "incidents": 4, "max_buildings": 2},
                            {"rank": 2, "site_id": 14, "incidents": 2, "max_buildings": 1}]
    assert answer.text == "Sites avec le plus d'incidents : 9 (4), 14 (2)."


def test_incidents_data_is_required():
    with pytest.raises(StructuredQueryError, match="not available"):
        StructuredQueryService(make_events()).incidents_by_site()
    empty = StructuredQueryService(make_events(), make_incidents().iloc[0:0])
    assert not empty.incidents_by_site().found


# ------------------------------------------------------------------ one event, one incident

def test_event_facts_come_from_the_table(service):
    answer = service.event_facts(1)

    assert answer.found
    assert answer.facts == {"event_id": 1, "building_id": 10, "site_id": 9, "start": "2016-01-20T03:00:00",
                            "end": "2016-01-20T10:00:00", "duration_hours": 8.0, "shape": "arrêt complet",
                            "duration": "soutenue", "scope": "majorité du site", "moment": "nuit",
                            "constant_reading": True, "priority": "haute", "priority_points": 8, "max_score": 0.987,
                            "incident_id": 872}
    assert answer.text == ("Événement 1 : bâtiment 10 (site 9). Période : du 2016-01-20 03:00 au 2016-01-20 10:00 (8 heures). "
                           "Catégorie : arrêt complet, soutenue, majorité du site, nuit. Lecture constante. "
                           "Priorité haute (8 points). Score maximal 0,987. Incident n°872.")


def test_event_facts_are_json_safe_and_skip_missing_values():
    events = make_events().drop(columns=["max_score", "flat_reading"])
    events.loc[events["event_id"] == 2, "priority_points"] = np.nan

    facts = StructuredQueryService(events).event_facts(2).facts

    json.dumps(facts)                                           # no numpy type, no NaN
    assert "max_score" not in facts and "priority_points" not in facts and "constant_reading" not in facts


def test_an_unknown_event_is_reported_as_not_found(service):
    answer = service.event_facts(9999)

    assert not answer.found and answer.facts == {}
    assert answer.text == "Aucun événement n°9999 dans les données."


def test_incident_facts(service):
    answer = service.incident_facts(872)

    assert answer.found
    assert answer.facts["n_events"] == 3 and answer.facts["n_buildings"] == 2 and answer.facts["site_id"] == 9
    assert "Part du site touchée : 92,9 %" in answer.text
    assert "3 événements dans 2 bâtiment(s)" in answer.text
    assert not service.incident_facts(1).found


def test_event_facts_in_english(service):
    text = service.event_facts(1, language="en").text

    assert text.startswith("Event 1 : building 10 (site 9). Period: from 2016-01-20 03:00 to 2016-01-20 10:00 (8 hours).")


# ------------------------------------------------------------------ dispatcher and guards

def test_answer_dispatches_on_the_metric(service):
    assert service.answer({"metric": "top_buildings", "n": 1}).table[0]["building_id"] == 10
    assert service.answer({"metric": "count_by_priority"}).facts["total"] == 10
    assert service.answer({"metric": "incidents_by_site", "n": 1}).table[0]["site_id"] == 9
    assert service.answer({"metric": "event_facts", "event_id": 3}).facts["event_id"] == 3
    assert service.answer({"metric": "incident_facts", "incident_id": 875}).facts["incident_id"] == 875


def test_unknown_metric_is_refused(service):
    with pytest.raises(StructuredQueryError, match="unknown metric"):
        service.answer({"metric": "drop_table"})
    with pytest.raises(StructuredQueryError):
        service.answer({})


def test_missing_columns_give_a_clear_error():
    service = StructuredQueryService(pd.DataFrame({"building_id": [1, 2]}))

    with pytest.raises(StructuredQueryError, match="priority"):
        service.count_events_by_priority()
    with pytest.raises(StructuredQueryError, match="event_id"):
        service.event_facts(1)
