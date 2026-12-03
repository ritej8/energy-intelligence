from copy import deepcopy

import pytest

from backend.rag.retrieval_query import build_retrieval_query
from rag_helpers import load_evidence


def test_every_label_adds_its_keywords():
    query = build_retrieval_query(load_evidence()[1227])

    assert "complete shutdown" in query               # shape
    assert "sustained" in query                       # duration
    assert "site-wide" in query                       # scope
    assert "night" in query                           # moment
    assert "frozen" in query                          # constant_reading is true
    assert "investigation checklist" in query


def test_no_constant_keywords_when_the_reading_is_not_constant():
    evidence = deepcopy(load_evidence()[1227])
    evidence["category"]["constant_reading"] = False

    assert "frozen" not in build_retrieval_query(evidence)


def test_query_is_deterministic_and_contains_no_numbers_or_names():
    evidence = load_evidence()[1227]

    first, second = build_retrieval_query(evidence), build_retrieval_query(evidence)

    assert first == second
    assert not any(ch.isdigit() for ch in first)
    assert "Education" not in first and "879" not in first


def test_two_different_events_give_different_queries():
    records = load_evidence()

    assert build_retrieval_query(records[1227]) != build_retrieval_query(records[2])


def test_unknown_label_is_refused():
    evidence = deepcopy(load_evidence()[1227])
    evidence["category"]["shape"] = "explosion"

    with pytest.raises(ValueError, match="shape"):
        build_retrieval_query(evidence)


def test_labels_match_the_decision_engine():
    from backend.rag import retrieval_query as rq

    categories = pytest.importorskip("categories")
    assert set(rq.SHAPE_TERMS) == set(categories.FORME)
    assert set(rq.DURATION_TERMS) == set(categories.DUREE)
    assert set(rq.SCOPE_TERMS) == set(categories.PORTEE)
    assert set(rq.MOMENT_TERMS) == set(categories.MOMENT)
