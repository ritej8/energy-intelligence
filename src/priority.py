"""Give each categorised event a priority level (Phase 3, task 3.3).

The priority is a small points system, so every level can be explained:
    shape (how bad it looks) + duration + scope + model confidence
    + constant reading (a reading that does not move for 6 hours or more).
Points are hypotheses to check on real events (see the notebook, section 5).
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from categories import (DUREE, FORME_DEEP, FORME_MODERATE, FORME_PARTIAL, FORME_SPIKE,
                        FORME_STOP, FORME_UNKNOWN, PORTEE_ALONE, PORTEE_SEVERAL, PORTEE_SITE)

LOW, MEDIUM, HIGH = "faible", "moyenne", "haute"
LEVELS = (LOW, MEDIUM, HIGH)

REQUIRED = ("cat_forme", "cat_duree", "cat_portee", "max_score")


@dataclass(frozen=True)
class PriorityRules:
    shape_points: dict = field(default_factory=lambda: {
        FORME_STOP: 3, FORME_DEEP: 2, FORME_SPIKE: 2, FORME_PARTIAL: 1,
        FORME_MODERATE: 0, FORME_UNKNOWN: 0})
    duration_points: dict = field(default_factory=lambda: {
        DUREE[0]: 0, DUREE[1]: 1, DUREE[2]: 2})            # ponctuelle, courte, soutenue
    scope_points: dict = field(default_factory=lambda: {
        PORTEE_ALONE: 0, PORTEE_SEVERAL: 1, PORTEE_SITE: 2})
    high_score: float = 0.98          # max_score at or above this adds the confidence point
    confidence_points: int = 1
    constant_points: int = 1          # event tagged flat_reading (92-99 % of them touch a real anomaly)
    high_min_points: int = 5          # total >= 5 -> haute (max possible is 9)
    medium_min_points: int = 3        # total 3 or 4 -> moyenne, below -> faible


def prioritize_events(events, rules=PriorityRules()):
    """Add priority_points, priority and priority_reasons to categorised events.

    `events` comes from categorize_events and needs cat_forme, cat_duree,
    cat_portee and max_score; the boolean column flat_reading is optional (absent
    counts as False). An unknown label raises an error instead of silently
    counting as zero.
    """
    missing = [c for c in REQUIRED if c not in events.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    ev = events.copy()
    if ev.empty:
        ev["priority_points"] = pd.Series(dtype=int)
        ev["priority"] = pd.Series(dtype=object)
        ev["priority_reasons"] = pd.Series(dtype=object)
        return ev

    shape = _points(ev["cat_forme"], rules.shape_points, "cat_forme")
    duration = _points(ev["cat_duree"], rules.duration_points, "cat_duree")
    scope = _points(ev["cat_portee"], rules.scope_points, "cat_portee")
    confidence = (ev["max_score"] >= rules.high_score).astype(int) * rules.confidence_points

    if "flat_reading" in ev.columns:
        constant = ev["flat_reading"].fillna(False).astype(bool).astype(int) * rules.constant_points
    else:
        constant = pd.Series(0, index=ev.index)

    total = shape + duration + scope + confidence + constant
    ev["priority_points"] = total
    ev["priority"] = np.select(
        [total >= rules.high_min_points, total >= rules.medium_min_points],
        [HIGH, MEDIUM], default=LOW)
    ev["priority_reasons"] = ("forme +" + shape.astype(str) + ", durée +" + duration.astype(str)
                              + ", portée +" + scope.astype(str) + ", score +" + confidence.astype(str)
                              + ", constante +" + constant.astype(str))
    return ev


def _points(labels, table, name):
    points = labels.map(table)
    if points.isna().any():
        unknown = sorted(set(labels[points.isna()].astype(str)))
        raise ValueError(f"Unknown label(s) in {name}: {unknown}")
    return points.astype(int)
