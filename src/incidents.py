"""Group events into incidents (Phase 3).

One power cut that hits 14 buildings of a site produces 14 events. An operator
wants ONE alert saying "14 buildings affected", not 14 alerts. An incident is a
set of events of the same site that overlap in time (chained: if A overlaps B
and B overlaps C, all three belong to the same incident).
"""

import pandas as pd

REQUIRED = ("event_id", "building_id", "site_id", "start", "end")


def add_incident_ids(events, max_gap_hours=0):
    """Add an `incident_id` column. Every event belongs to exactly one incident.

    Two events of the same site join the same incident when one starts at most
    `max_gap_hours` after the latest end of the events before it. With
    max_gap_hours=0 the events must share at least one hour (an event starting
    at the exact hour another one ends overlaps it). Events that merely follow
    each other, or belong to different sites, stay separate.
    """
    missing = [c for c in REQUIRED if c not in events.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    if max_gap_hours < 0:
        raise ValueError("max_gap_hours must be >= 0")

    ev = events.copy()
    if ev.empty:
        ev["incident_id"] = pd.Series(dtype=int)
        return ev

    order = ev.sort_values(["site_id", "start", "end"])
    running_end = order.groupby("site_id")["end"].cummax()             # latest end so far, per site
    previous_end = running_end.groupby(order["site_id"]).shift()        # ... of the events before this one
    starts_new = previous_end.isna() | (order["start"] > previous_end + pd.Timedelta(hours=max_gap_hours))
    ev["incident_id"] = starts_new.cumsum().reindex(ev.index).astype(int)
    return ev


def summarize_incidents(events, site_sizes=None):
    """One row per incident, from events that have an incident_id.

    Columns: incident_id, site_id, start, end, duration_hours, n_events,
    n_buildings, total_event_hours, plus (when available) site_share_affected,
    max_score, priority and priority_points (those of the most severe event),
    main_event_id and main_category.
    """
    if "incident_id" not in events.columns:
        raise ValueError("Run add_incident_ids first")
    base = ["incident_id", "site_id", "start", "end", "duration_hours",
            "n_events", "n_buildings", "total_event_hours"]
    if events.empty:
        return pd.DataFrame(columns=base)

    has_priority = {"priority", "priority_points"} <= set(events.columns)
    has_score = "max_score" in events.columns

    g = events.groupby("incident_id")
    out = pd.DataFrame({
        "site_id": g["site_id"].first(),
        "start": g["start"].min(),
        "end": g["end"].max(),
        "n_events": g["event_id"].size(),
        "n_buildings": g["building_id"].nunique(),
        "total_event_hours": g["duration_hours"].sum(),
    })
    out["duration_hours"] = (out["end"] - out["start"]).dt.total_seconds() / 3600 + 1
    if has_score:
        out["max_score"] = g["max_score"].max()
    if site_sizes is not None:
        out["site_share_affected"] = out["n_buildings"] / out["site_id"].map(site_sizes)

    # The most severe event represents the incident (priority points, then score)
    sort_cols = (["priority_points"] if has_priority else []) + (["max_score"] if has_score else [])
    if sort_cols:
        top = events.sort_values(sort_cols, ascending=False).groupby("incident_id").head(1).set_index("incident_id")
        out["main_event_id"] = top["event_id"]
        if "category" in top.columns:
            out["main_category"] = top["category"]
        if has_priority:
            out["priority_points"] = top["priority_points"]
            out["priority"] = top["priority"]

    out = out.reset_index()
    order_by = (["priority_points"] if has_priority else []) + ["n_buildings"]
    return out.sort_values(order_by, ascending=False).reset_index(drop=True)
