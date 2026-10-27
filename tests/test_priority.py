import pandas as pd
import pytest

from priority import HIGH, LOW, MEDIUM, PriorityRules, prioritize_events


def event(forme="écart modéré", duree="ponctuelle", portee="propre au bâtiment", score=0.95):
    return {"cat_forme": forme, "cat_duree": duree, "cat_portee": portee, "max_score": score}


def run(*rows, rules=PriorityRules()):
    return prioritize_events(pd.DataFrame(list(rows)), rules)


def test_lowest_possible_event_is_low_with_zero_points():
    out = run(event())
    assert out.loc[0, "priority_points"] == 0
    assert out.loc[0, "priority"] == LOW


def test_highest_possible_event_is_high_with_eight_points():
    out = run(event("arrêt complet", "soutenue", "majorité du site", 0.999))
    assert out.loc[0, "priority_points"] == 8
    assert out.loc[0, "priority"] == HIGH


@pytest.mark.parametrize("forme,points", [
    ("arrêt complet", 3), ("chute profonde", 2), ("pic", 2),
    ("baisse partielle", 1), ("écart modéré", 0), ("indéterminée", 0)])
def test_shape_points(forme, points):
    assert run(event(forme=forme, score=0.9)).loc[0, "priority_points"] == points


@pytest.mark.parametrize("duree,points", [("ponctuelle", 0), ("courte", 1), ("soutenue", 2)])
def test_duration_points(duree, points):
    assert run(event(duree=duree, score=0.9)).loc[0, "priority_points"] == points


@pytest.mark.parametrize("portee,points", [
    ("propre au bâtiment", 0), ("plusieurs bâtiments", 1), ("majorité du site", 2)])
def test_scope_points(portee, points):
    assert run(event(portee=portee, score=0.9)).loc[0, "priority_points"] == points


def test_confidence_point_threshold_is_inclusive():
    assert run(event(score=0.98)).loc[0, "priority_points"] == 1
    assert run(event(score=0.9799)).loc[0, "priority_points"] == 0


@pytest.mark.parametrize("points_event,expected", [
    (event("baisse partielle", "courte", score=0.9), LOW),               # 2
    (event("chute profonde", "courte", score=0.9), MEDIUM),              # 3
    (event("chute profonde", "courte", "plusieurs bâtiments", 0.9), MEDIUM),   # 4
    (event("chute profonde", "soutenue", "plusieurs bâtiments", 0.9), HIGH),   # 5
])
def test_level_boundaries(points_event, expected):
    assert run(points_event).loc[0, "priority"] == expected


def test_reasons_explain_the_points():
    out = run(event("arrêt complet", "soutenue", "plusieurs bâtiments", 0.99))
    assert out.loc[0, "priority_reasons"] == "forme +3, durée +2, portée +1, score +1, constante +0"


def test_unknown_label_raises():
    with pytest.raises(ValueError, match="Unknown"):
        run(event(forme="inconnue"))


def test_missing_columns_raise():
    with pytest.raises(ValueError):
        prioritize_events(pd.DataFrame([event()]).drop(columns="max_score"))


def test_custom_rules():
    rules = PriorityRules(high_min_points=2, medium_min_points=1)
    assert run(event("chute profonde", score=0.9), rules=rules).loc[0, "priority"] == HIGH


def test_empty_input_returns_empty_with_columns():
    empty = pd.DataFrame(columns=["cat_forme", "cat_duree", "cat_portee", "max_score"])
    out = prioritize_events(empty)
    assert out.empty and {"priority", "priority_points", "priority_reasons"} <= set(out.columns)


def test_input_is_not_modified():
    df = pd.DataFrame([event()])
    prioritize_events(df)
    assert "priority" not in df.columns


def test_constant_reading_adds_one_point_and_can_raise_the_level():
    base = event("chute profonde", "soutenue", "plusieurs bâtiments", 0.9)       # 2 + 2 + 1 = 5 -> haute already
    four = event("chute profonde", "courte", "plusieurs bâtiments", 0.9)         # 2 + 1 + 1 = 4 -> moyenne
    df = pd.DataFrame([base, four, four])
    df["flat_reading"] = [False, False, True]
    out = prioritize_events(df)
    assert list(out["priority_points"]) == [5, 4, 5]
    assert list(out["priority"]) == [HIGH, MEDIUM, HIGH]
    assert out.loc[2, "priority_reasons"].endswith("constante +1")


def test_flat_reading_column_is_optional_and_nan_counts_as_false():
    out = run(event("arrêt complet", "soutenue", "majorité du site", 0.999))
    assert out.loc[0, "priority_points"] == 8
    df = pd.DataFrame([event("arrêt complet", "soutenue", "majorité du site", 0.999)])
    df["flat_reading"] = [None]
    assert prioritize_events(df).loc[0, "priority_points"] == 8


def test_highest_possible_event_with_constant_reading_has_nine_points():
    df = pd.DataFrame([event("arrêt complet", "soutenue", "majorité du site", 0.999)])
    df["flat_reading"] = [True]
    assert prioritize_events(df).loc[0, "priority_points"] == 9
