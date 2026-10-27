"""Describe each anomaly event with one label per dimension (Phase 3, task 3.2).

A label states WHAT THE DATA SHOWS (duration, shape, scope, moment), never a
cause. Thresholds live in `CategoryRules`; the ones marked "to validate" in the
project report are hypotheses and must be checked on real events.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

# Labels (French, as in the report and the dashboard)
DUREE = ("ponctuelle", "courte", "soutenue")

FORME_STOP = "arrêt complet"
FORME_DEEP = "chute profonde"
FORME_PARTIAL = "baisse partielle"
FORME_SPIKE = "pic"
FORME_MODERATE = "écart modéré"
FORME_UNKNOWN = "indéterminée"
FORME = (FORME_STOP, FORME_DEEP, FORME_PARTIAL, FORME_SPIKE, FORME_MODERATE, FORME_UNKNOWN)

PORTEE_SITE = "majorité du site"
PORTEE_SEVERAL = "plusieurs bâtiments"
PORTEE_ALONE = "propre au bâtiment"
PORTEE = (PORTEE_SITE, PORTEE_SEVERAL, PORTEE_ALONE)

MOMENT = ("sur plusieurs jours", "week-end", "nuit", "journée de semaine")
FLAT_LABEL = "valeur constante"

REQUIRED = ("event_id", "building_id", "site_id", "start", "end", "duration_hours",
            "ratio_min", "ratio_max", "peak_time")


@dataclass(frozen=True)
class CategoryRules:
    # Duration
    short_max_hours: int = 6              # 1 h = ponctuelle, 2..6 = courte, above = soutenue
    # Shape (ratios are reading / expected reading for the same hour of the week)
    stop_ratio: float = 0.05              # ratio_min below -> arrêt complet
    deep_drop_ratio: float = 0.25         # ratio_min below -> chute profonde
    partial_drop_ratio: float = 0.75      # ratio_min below -> baisse partielle (to validate)
    spike_ratio: float = 1.5              # ratio_max at or above -> pic
    # Scope: share of the site's buildings with an overlapping event
    site_majority_share: float = 0.8      # at least this share ... (to validate)
    site_majority_min_buildings: int = 3  # ... and at least this many buildings -> majorité du site
    site_several_share: float = 0.2       # at least this share ...
    site_several_min_buildings: int = 2   # ... and this many buildings -> plusieurs bâtiments
    # Moment
    multi_day_hours: int = 24             # duration above -> sur plusieurs jours
    night_start_hour: int = 22            # night = [22:00, 06:00)
    night_end_hour: int = 6
    # Flat reading: the reading does not move during a long event
    flat_min_hours: int = 6
    flat_tolerance: float = 1e-6


def categorize_events(events, site_sizes, rules=CategoryRules()):
    """Add category columns to an events DataFrame (from group_into_events).

    Parameters
    ----------
    events : DataFrame with the columns in REQUIRED. Timestamps are local site time.
        Optional: reading_range (max - min of meter_reading over the event), used
        to flag a constant reading.
    site_sizes : Series indexed by site_id, number of buildings in each site
        (for example scores.groupby("site_id")["building_id"].nunique()).
    rules : CategoryRules.

    Returns
    -------
    A copy of `events` with: cat_duree, cat_forme, cat_portee, cat_moment,
    flat_reading (bool), site_buildings_affected, site_share_affected, and
    category (the four labels joined, plus "valeur constante" when flat).
    """
    missing = [c for c in REQUIRED if c not in events.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    ev = events.copy()
    if ev.empty:
        for c in ("cat_duree", "cat_forme", "cat_portee", "cat_moment", "category"):
            ev[c] = pd.Series(dtype=object)
        ev["flat_reading"] = pd.Series(dtype=bool)
        ev["site_buildings_affected"] = pd.Series(dtype=int)
        ev["site_share_affected"] = pd.Series(dtype=float)
        return ev

    # 1. Duration (first true rule wins)
    d = ev["duration_hours"]
    ev["cat_duree"] = np.select(
        [d <= 1, d <= rules.short_max_hours], [DUREE[0], DUREE[1]], default=DUREE[2])

    # 2. Shape, from ratio_min / ratio_max (reading divided by its reference).
    #    A drop wins over a spike (anomalies are mostly drops).
    lo, hi = ev["ratio_min"], ev["ratio_max"]
    ev["cat_forme"] = np.select(
        [lo.isna() | hi.isna(),                      # no reference available -> cannot judge
         lo < rules.stop_ratio,
         lo < rules.deep_drop_ratio,
         lo < rules.partial_drop_ratio,
         hi >= rules.spike_ratio],
        [FORME_UNKNOWN, FORME_STOP, FORME_DEEP, FORME_PARTIAL, FORME_SPIKE],
        default=FORME_MODERATE)

    # 3. Scope: how many buildings of the same site have an event overlapping this one
    affected = _buildings_affected(ev)
    size = ev["site_id"].map(site_sizes)
    ev["site_buildings_affected"] = affected.to_numpy()
    ev["site_share_affected"] = (affected / size).to_numpy()
    n, share = ev["site_buildings_affected"], ev["site_share_affected"]
    ev["cat_portee"] = np.select(
        [(n >= rules.site_majority_min_buildings) & (share >= rules.site_majority_share),
         (n >= rules.site_several_min_buildings) & (share >= rules.site_several_share)],
        [PORTEE_SITE, PORTEE_SEVERAL], default=PORTEE_ALONE)

    # 4. Moment: from the hour of the peak score; long events have no single moment
    peak = pd.to_datetime(ev["peak_time"])
    hour, weekday = peak.dt.hour, peak.dt.dayofweek
    is_night = (hour >= rules.night_start_hour) | (hour < rules.night_end_hour)
    ev["cat_moment"] = np.select(
        [d > rules.multi_day_hours, weekday >= 5, is_night],
        [MOMENT[0], MOMENT[1], MOMENT[2]], default=MOMENT[3])

    # Extra descriptor: a reading that does not change during a long event
    if "reading_range" in ev.columns:
        ev["flat_reading"] = ((ev["reading_range"] <= rules.flat_tolerance)
                              & (d >= rules.flat_min_hours)).to_numpy()
    else:
        ev["flat_reading"] = False

    ev["category"] = (ev["cat_forme"] + " · " + ev["cat_duree"] + " · "
                      + ev["cat_portee"] + " · " + ev["cat_moment"]
                      + np.where(ev["flat_reading"], " · " + FLAT_LABEL, ""))
    return ev


def _buildings_affected(ev):
    """For each event: distinct buildings of its site with an overlapping event (itself included)."""
    cols = ["event_id", "site_id", "building_id", "start", "end"]
    pairs = ev[cols].merge(ev[cols], on="site_id", suffixes=("_a", "_b"))
    pairs = pairs[(pairs["start_a"] <= pairs["end_b"]) & (pairs["start_b"] <= pairs["end_a"])]
    counts = pairs.groupby("event_id_a")["building_id_b"].nunique()
    return ev["event_id"].map(counts).astype(int)
