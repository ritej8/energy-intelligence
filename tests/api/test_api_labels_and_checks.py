"""Tests that need no database."""

import sys
from pathlib import Path

import pandas as pd
import pytest

import categories
import priority
from backend.app.domain import labels
from backend.app.ingestion import checks

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))


def test_label_vocabularies_match_the_pipeline():
    assert labels.PRIORITIES == priority.LEVELS
    assert labels.DUREES == categories.DUREE
    assert labels.FORMES == categories.FORME
    assert labels.PORTEES == categories.PORTEE
    assert labels.MOMENTS == categories.MOMENT


def test_priority_reasons_are_parsed_into_five_integers():
    parsed = checks.parse_priority_reasons("forme +3, durée +2, portée +1, score +1, constante +0")
    assert parsed == {"points_shape": 3, "points_duration": 2, "points_scope": 1,
                      "points_score": 1, "points_constant": 0}


@pytest.mark.parametrize("text", ["", "forme +3", None, "forme +3, durée +2, portée +1, score +1, constante +x"])
def test_unexpected_priority_reasons_are_rejected(text):
    assert checks.parse_priority_reasons(text) is None


def test_priority_reasons_produced_by_priority_py_are_always_parseable():
    events = pd.DataFrame({
        "cat_forme": [categories.FORME_STOP, categories.FORME_UNKNOWN], "cat_duree": ["soutenue", "courte"],
        "cat_portee": [categories.PORTEE_SITE, categories.PORTEE_ALONE], "max_score": [0.99, 0.5],
        "flat_reading": [True, False]})
    result = priority.prioritize_events(events)
    for text, points in zip(result["priority_reasons"], result["priority_points"]):
        assert sum(checks.parse_priority_reasons(text).values()) == points


def test_export_buildings_metadata_keeps_missing_values_missing(tmp_path):
    import export_buildings_metadata as script
    source = tmp_path / "features.parquet"
    pd.DataFrame({
        "building_id": [1, 1, 2, 2], "site_id": [10.0, 10.0, 20.0, 20.0], "primary_use": ["Office"] * 2 + ["Lodging"] * 2,
        "square_feet": [500, 500, 800, 800], "year_built": [1990.0, 1990.0, None, None],
        "floor_count": [None] * 4}).to_parquet(source)
    buildings, report = script.build([str(source)])
    assert list(buildings["building_id"]) == [1, 2]
    assert pd.isna(buildings.loc[1, "year_built"]) and buildings.loc[0, "year_built"] == 1990
    assert any("floor_count: 100% missing" in line for line in report)
