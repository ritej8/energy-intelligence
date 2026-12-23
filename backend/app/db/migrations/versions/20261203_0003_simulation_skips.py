"""Persist per-measurement feature invalidity reasons for replay runs.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "simulation_skips",
        sa.Column("simulation_run_id", sa.Integer(), nullable=False),
        sa.Column("building_id", sa.Integer(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=False), nullable=False),
        sa.Column("invalid_features", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["simulation_run_id", "building_id"],
            ["simulation_run_buildings.simulation_run_id", "simulation_run_buildings.building_id"],
            name=op.f("fk_simulation_skips_simulation_run_id_simulation_run_buildings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "simulation_run_id", "building_id", "ts",
            name=op.f("pk_simulation_skips"),
        ),
    )
    op.create_index(
        "ix_simulation_skips_run_ts",
        "simulation_skips",
        ["simulation_run_id", "ts", "building_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_simulation_skips_run_ts", table_name="simulation_skips")
    op.drop_table("simulation_skips")
