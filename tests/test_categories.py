import pandas as pd
import pytest

from categories import CategoryRules, categorize_events

# 2016-03-01 is a Tuesday, 2016-03-05 a Saturday, 2016-03-06 a Sunday
TUE = pd.Timestamp("2016-03-01")
SAT = pd.Timestamp("2016-03-05")


def one_event(duration=3, ratio_min=1.0, ratio_max=1.0, peak="2016-03-01 10:00",
              site_id=1, building_id=1, event_id=1, start="2016-03-01 10:00"):
    start = pd.Timestamp(start)
    return {
        "event_id": event_id, "building_id": building_id, "site_id": site_id,
        "start": start, "end": start + pd.Timedelta(hours=duration - 1),
        "duration_hours": float(duration), "ratio_min": ratio_min, "ratio_max": ratio_max,
        "peak_time": pd.Timestamp(peak),
    }


def run(rows, site_sizes=None):
    sizes = pd.Series({1: 10, 2: 10, 3: 2} if site_sizes is None else site_sizes)
    return categorize_events(pd.DataFrame(rows), sizes)


@pytest.mark.parametrize("hours,expected", [
    (1, "ponctuelle"), (2, "courte"), (6, "courte"), (7, "soutenue"), (40, "soutenue")])
def test_duration_labels(hours, expected):
    assert run([one_event(duration=hours)]).loc[0, "cat_duree"] == expected


@pytest.mark.parametrize("rmin,rmax,expected", [
    (0.00, 1.0, "arrêt complet"),
    (0.049, 1.0, "arrêt complet"),
    (0.05, 1.0, "chute profonde"),          # 0.05 is not below 0.05
    (0.10, 1.0, "chute profonde"),
    (0.25, 1.0, "baisse partielle"),        # 0.25 is not below 0.25
    (0.60, 1.0, "baisse partielle"),
    (0.75, 1.0, "écart modéré"),
    (0.90, 1.6, "pic"),
    (0.90, 1.2, "écart modéré"),
    (0.10, 2.0, "chute profonde"),          # a drop wins over a spike
    (0.60, 2.0, "baisse partielle"),
    (0.00, 3.0, "arrêt complet"),
])
def test_shape_labels(rmin, rmax, expected):
    assert run([one_event(ratio_min=rmin, ratio_max=rmax)]).loc[0, "cat_forme"] == expected


@pytest.mark.parametrize("peak,duration,expected", [
    ("2016-03-01 23:00", 3, "nuit"),
    ("2016-03-01 05:00", 3, "nuit"),
    ("2016-03-01 06:00", 3, "journée de semaine"),
    ("2016-03-01 21:00", 3, "journée de semaine"),
    ("2016-03-05 03:00", 3, "week-end"),     # weekend wins over night
    ("2016-03-06 14:00", 3, "week-end"),
    ("2016-03-01 10:00", 30, "sur plusieurs jours"),
    ("2016-03-05 10:00", 30, "sur plusieurs jours"),
])
def test_moment_labels(peak, duration, expected):
    assert run([one_event(peak=peak, duration=duration)]).loc[0, "cat_moment"] == expected


def site_events(site_id, buildings, start="2016-03-01 10:00", duration=3):
    return [one_event(site_id=site_id, building_id=b, event_id=100 * site_id + b,
                      start=start, duration=duration) for b in buildings]


def test_majority_of_site_when_most_buildings_overlap():
    out = run(site_events(1, list(range(1, 9))))         # 8 of 10 buildings = 80 %
    assert (out["cat_portee"] == "majorité du site").all()
    assert (out["site_buildings_affected"] == 8).all()


def test_several_buildings_between_20_and_80_percent():
    for buildings in ([1, 2], [1, 2, 3, 4], list(range(1, 8))):   # 20 %, 40 %, 70 %
        out = run(site_events(1, buildings))
        assert (out["cat_portee"] == "plusieurs bâtiments").all(), buildings


def test_single_building_is_alone():
    out = run(site_events(1, [1]))
    assert (out["cat_portee"] == "propre au bâtiment").all()


def test_small_site_with_all_buildings_is_several_not_majority():
    out = run(site_events(3, [1, 2]))                    # site of 2 buildings, both hit
    assert (out["cat_portee"] == "plusieurs bâtiments").all()
    assert (out["site_share_affected"] == 1.0).all()


def test_non_overlapping_events_do_not_count():
    rows = site_events(1, [1, 2, 3, 4, 5], start="2016-03-01 10:00") \
        + [one_event(site_id=1, building_id=6, event_id=999, start="2016-03-03 10:00")]
    out = run(rows).set_index("event_id")
    assert out.loc[999, "site_buildings_affected"] == 1
    assert out.loc[999, "cat_portee"] == "propre au bâtiment"
    assert out.loc[101, "site_buildings_affected"] == 5
    assert out.loc[101, "cat_portee"] == "plusieurs bâtiments"


def test_other_sites_do_not_count():
    rows = site_events(1, [1, 2]) + site_events(2, [3, 4, 5])
    out = run(rows).set_index("event_id")
    assert out.loc[101, "site_buildings_affected"] == 2


def test_same_building_counts_once():
    rows = site_events(1, [1, 2, 3, 4, 5])
    rows.append(one_event(site_id=1, building_id=1, event_id=555, start="2016-03-01 11:00"))
    out = run(rows).set_index("event_id")
    assert out.loc[101, "site_buildings_affected"] == 5


def test_category_string_and_columns():
    out = run([one_event(duration=10, ratio_min=0.1, peak="2016-03-01 23:00")])
    assert out.loc[0, "category"] == "chute profonde · soutenue · propre au bâtiment · nuit"
    assert {"cat_duree", "cat_forme", "cat_portee", "cat_moment"} <= set(out.columns)


def test_custom_rules():
    rules = CategoryRules(deep_drop_ratio=0.5)
    out = categorize_events(pd.DataFrame([one_event(ratio_min=0.4)]), pd.Series({1: 10}), rules)
    assert out.loc[0, "cat_forme"] == "chute profonde"


def test_flat_reading_flag_and_category_suffix():
    flat = one_event(duration=10)
    flat["reading_range"] = 0.0
    moving = one_event(duration=10, event_id=2, building_id=2)
    moving["reading_range"] = 25.0
    short_flat = one_event(duration=3, event_id=3, building_id=3)
    short_flat["reading_range"] = 0.0                    # too short to call it constant
    out = run([flat, moving, short_flat]).set_index("event_id")
    assert out.loc[1, "flat_reading"] and out.loc[1, "category"].endswith("valeur constante")
    assert not out.loc[2, "flat_reading"] and "valeur constante" not in out.loc[2, "category"]
    assert not out.loc[3, "flat_reading"]


def test_flat_reading_false_without_reading_range():
    out = run([one_event(duration=10)])
    assert not out.loc[0, "flat_reading"]


def test_empty_events_returns_empty_with_columns():
    empty = pd.DataFrame(columns=["event_id", "building_id", "site_id", "start", "end",
                                  "duration_hours", "ratio_min", "ratio_max", "peak_time"])
    out = categorize_events(empty, pd.Series({1: 10}))
    assert out.empty and "category" in out.columns


def test_missing_columns_raise():
    with pytest.raises(ValueError):
        categorize_events(pd.DataFrame([one_event()]).drop(columns="ratio_max"), pd.Series({1: 10}))


def test_missing_reference_gives_undetermined_shape():
    out = run([one_event(ratio_min=float("nan"), ratio_max=float("nan"))])
    assert out.loc[0, "cat_forme"] == "indéterminée"
