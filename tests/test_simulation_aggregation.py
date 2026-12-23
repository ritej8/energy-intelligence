import pandas as pd

from categories import categorize_events
from events import group_into_events
from incidents import add_incident_ids, summarize_incidents
from priority import prioritize_events

from backend.app.services.simulation_aggregation import build_simulation_aggregates


T0 = pd.Timestamp("2016-03-01 00:00")


def _scores() -> pd.DataFrame:
    rows = []
    for building_id in (101, 102, 103):
        for hour in range(8):
            score = 0.1
            if building_id == 101 and hour in (1, 2, 4):
                score = 0.97
            if building_id == 102 and hour in (2, 3):
                score = 0.99
            reading = 100.0 + hour
            rows.append({
                "building_id": building_id,
                "site_id": 1,
                "timestamp": T0 + pd.Timedelta(hours=hour),
                "score": score,
                "meter_reading": reading,
                "mediane_ref": 100.0,
                "expected_reading": 100.0,
            })
    return pd.DataFrame(rows)


def test_aggregates_match_phase3_event_and_incident_rules():
    source = _scores()
    site_sizes = {1: 3}
    period_end = (T0 + pd.Timedelta(hours=7)).to_pydatetime()

    events, incidents = build_simulation_aggregates(
        source,
        threshold=0.9,
        max_event_gap_hours=0,
        period_start=T0.to_pydatetime(),
        period_end=period_end,
        site_sizes=site_sizes,
    )

    reference = source.copy()
    reference["ratio_expected"] = (
        reference["meter_reading"] / reference["expected_reading"]
    )
    reference_events = group_into_events(
        reference,
        threshold=0.9,
        max_gap=0,
        ratio_column="ratio_expected",
    )
    reference_events = categorize_events(
        reference_events,
        pd.Series(site_sizes),
    )
    reference_events = prioritize_events(reference_events)
    reference_events = add_incident_ids(reference_events)
    reference_incidents = summarize_incidents(
        reference_events,
        pd.Series(site_sizes),
    )

    event_columns = (
        "event_id", "building_id", "site_id", "start", "end", "duration_hours",
        "scored_hours", "missing_hours", "anomalous_hours", "seed_hours", "max_score",
        "mean_score", "peak_time", "ratio_min", "ratio_mean", "ratio_max",
        "reading_range", "cat_duree", "cat_forme", "cat_portee", "cat_moment",
        "flat_reading", "category", "priority_points", "priority", "incident_id",
    )
    incident_columns = (
        "incident_id", "site_id", "start", "end", "n_events", "n_buildings",
        "total_event_hours", "duration_hours", "max_score", "priority_points", "priority",
    )
    pd.testing.assert_frame_equal(
        events[list(event_columns)].reset_index(drop=True),
        reference_events[list(event_columns)].reset_index(drop=True),
        check_dtype=False,
    )
    pd.testing.assert_frame_equal(
        incidents[list(incident_columns)].reset_index(drop=True),
        reference_incidents[list(incident_columns)].reset_index(drop=True),
        check_dtype=False,
    )


def test_empty_scores_create_no_events_or_incidents():
    source = _scores().assign(score=0.1)
    events, incidents = build_simulation_aggregates(
        source,
        threshold=0.9,
        max_event_gap_hours=0,
        period_start=T0.to_pydatetime(),
        period_end=(T0 + pd.Timedelta(hours=7)).to_pydatetime(),
        site_sizes={1: 3},
    )

    assert events.empty
    assert incidents.empty


def test_event_touching_replay_boundary_is_marked_partial():
    source = _scores()
    source.loc[
        (source["building_id"] == 101)
        & (source["timestamp"] == T0 + pd.Timedelta(hours=1)),
        "score",
    ] = 0.99
    events, incidents = build_simulation_aggregates(
        source,
        threshold=0.9,
        max_event_gap_hours=0,
        period_start=(T0 + pd.Timedelta(hours=1)).to_pydatetime(),
        period_end=(T0 + pd.Timedelta(hours=7)).to_pydatetime(),
        site_sizes={1: 3},
    )

    boundary_events = events[
        (events["building_id"] == 101)
        & (events["start"] == T0 + pd.Timedelta(hours=1))
    ]
    assert len(boundary_events) == 1
    assert bool(boundary_events.iloc[0]["is_partial"])
    incident_id = int(boundary_events.iloc[0]["incident_id"])
    assert bool(incidents.loc[incidents["incident_id"] == incident_id, "is_partial"].iloc[0])

