import pandas as pd
import pytest

from incidents import add_incident_ids, summarize_incidents

T0 = pd.Timestamp("2016-03-01 00:00")


def ev(event_id, building_id, site_id, start_h, end_h, **extra):
    return {"event_id": event_id, "building_id": building_id, "site_id": site_id,
            "start": T0 + pd.Timedelta(hours=start_h), "end": T0 + pd.Timedelta(hours=end_h),
            "duration_hours": float(end_h - start_h + 1), **extra}


def ids(rows, **kw):
    out = add_incident_ids(pd.DataFrame(rows), **kw)
    return dict(zip(out["event_id"], out["incident_id"]))


def test_overlapping_events_of_one_site_share_an_incident():
    got = ids([ev(1, 10, 1, 0, 5), ev(2, 11, 1, 3, 8)])
    assert got[1] == got[2]


def test_same_hour_boundary_counts_as_overlap():
    got = ids([ev(1, 10, 1, 0, 5), ev(2, 11, 1, 5, 9)])      # share hour 5
    assert got[1] == got[2]


def test_events_that_only_follow_each_other_stay_separate():
    got = ids([ev(1, 10, 1, 0, 5), ev(2, 11, 1, 6, 9)])      # no shared hour
    assert got[1] != got[2]


def test_max_gap_bridges_small_holes():
    rows = [ev(1, 10, 1, 0, 5), ev(2, 11, 1, 8, 9)]           # 2 hours between 5 and 8 -> gap of 3
    assert ids(rows)[1] != ids(rows)[2]
    assert ids(rows, max_gap_hours=3)[1] == ids(rows, max_gap_hours=3)[2]
    assert ids(rows, max_gap_hours=2)[1] != ids(rows, max_gap_hours=2)[2]


def test_chain_of_overlaps_forms_one_incident():
    got = ids([ev(1, 10, 1, 0, 4), ev(2, 11, 1, 3, 8), ev(3, 12, 1, 7, 12)])   # 1~2, 2~3, 1 and 3 do not overlap
    assert got[1] == got[2] == got[3]


def test_a_long_event_swallows_a_later_short_one():
    got = ids([ev(1, 10, 1, 0, 50), ev(2, 11, 1, 5, 6), ev(3, 12, 1, 20, 22)])
    assert got[1] == got[2] == got[3]


def test_different_sites_never_mix():
    got = ids([ev(1, 10, 1, 0, 5), ev(2, 20, 2, 0, 5)])
    assert got[1] != got[2]


def test_every_event_gets_one_incident_and_order_is_kept():
    rows = [ev(3, 12, 1, 20, 22), ev(1, 10, 1, 0, 5), ev(2, 11, 2, 0, 5)]
    out = add_incident_ids(pd.DataFrame(rows))
    assert list(out["event_id"]) == [3, 1, 2]
    assert out["incident_id"].notna().all()
    assert out["incident_id"].nunique() == 3


def test_empty_and_invalid_inputs():
    empty = pd.DataFrame(columns=["event_id", "building_id", "site_id", "start", "end"])
    assert "incident_id" in add_incident_ids(empty).columns
    with pytest.raises(ValueError):
        add_incident_ids(pd.DataFrame([ev(1, 10, 1, 0, 5)]).drop(columns="site_id"))
    with pytest.raises(ValueError):
        add_incident_ids(pd.DataFrame([ev(1, 10, 1, 0, 5)]), max_gap_hours=-1)


def test_summary_counts_buildings_and_picks_the_main_event():
    rows = [
        ev(1, 10, 1, 0, 5, priority_points=8, priority="haute", max_score=0.99, category="A"),
        ev(2, 11, 1, 2, 9, priority_points=5, priority="haute", max_score=0.97, category="B"),
        ev(3, 10, 1, 4, 6, priority_points=2, priority="faible", max_score=0.95, category="C"),
        ev(4, 30, 2, 0, 1, priority_points=1, priority="faible", max_score=0.92, category="D"),
    ]
    out = summarize_incidents(add_incident_ids(pd.DataFrame(rows)), site_sizes=pd.Series({1: 4, 2: 10}))
    big = out[out["site_id"] == 1].iloc[0]
    assert big["n_events"] == 3 and big["n_buildings"] == 2
    assert big["start"] == T0 and big["end"] == T0 + pd.Timedelta(hours=9)
    assert big["duration_hours"] == 10
    assert big["main_event_id"] == 1 and big["main_category"] == "A"
    assert big["priority"] == "haute" and big["priority_points"] == 8
    assert big["site_share_affected"] == 0.5
    assert out.iloc[0]["site_id"] == 1                      # most severe first
    assert len(out) == 2


def test_summary_requires_incident_ids():
    with pytest.raises(ValueError):
        summarize_incidents(pd.DataFrame([ev(1, 10, 1, 0, 5)]))
