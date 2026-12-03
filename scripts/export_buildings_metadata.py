"""Build buildings.parquet (one row per building) from the Phase 1/2 feature files.

    python scripts/export_buildings_metadata.py processed/features_train.parquet data/phase3/buildings.parquet
    python scripts/export_buildings_metadata.py processed/features_train.parquet processed/features_test.parquet out.parquet

It checks that each descriptive column has a single value per building and reports the
share of missing values (year_built and floor_count often have many). Missing stays missing.
"""

import sys
from pathlib import Path

import pandas as pd

COLUMNS = ["building_id", "site_id", "primary_use", "square_feet", "year_built", "floor_count"]


def build(sources: list[str]) -> tuple[pd.DataFrame, list[str]]:
    frame = pd.concat([pd.read_parquet(s, columns=COLUMNS) for s in sources], ignore_index=True)
    report = []
    for column in COLUMNS[1:]:
        varying = int((frame.groupby("building_id")[column].nunique(dropna=True) > 1).sum())
        if varying:
            report.append(f"WARNING {column}: {varying} building(s) have several different values (the first is kept)")
    buildings = frame.groupby("building_id", as_index=False).first()
    for column in ("site_id", "square_feet", "year_built", "floor_count"):
        buildings[column] = pd.to_numeric(buildings[column]).round().astype("Int64")
    for column in COLUMNS[1:]:
        report.append(f"{column}: {buildings[column].isna().mean():.0%} missing over {len(buildings)} buildings")
    return buildings[COLUMNS], report


def main(args: list[str]) -> None:
    if len(args) < 2:
        raise SystemExit(__doc__)
    *sources, target = args
    buildings, report = build(sources)
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    buildings.to_parquet(target, index=False)
    print("\n".join(report))
    print(f"{len(buildings)} buildings written to {target}")


if __name__ == "__main__":
    main(sys.argv[1:])
