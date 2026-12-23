"""Persist isolated historical replay runs and outputs.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03
"""
import os
from collections.abc import Sequence

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source_run_id", sa.Integer(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=False), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=False), nullable=False),
        sa.Column("speed", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("state", sa.String(length=20), server_default=sa.text("'idle'"), nullable=False),
        sa.Column("last_processed_ts", sa.DateTime(timezone=False), nullable=True),
        sa.Column("total_measurements", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("processed_measurements", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("scored_measurements", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("skipped_measurements", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("anomaly_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("incident_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("model_sha256", sa.String(length=64), nullable=True),
        sa.Column("preprocessing_version", sa.String(length=40), nullable=True),
        sa.Column("feature_names", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_code", sa.String(length=40), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("period_start <= period_end", name=op.f("ck_simulation_runs_period_order")),
        sa.CheckConstraint("speed IN (1, 5, 10, 60)", name=op.f("ck_simulation_runs_speed_value")),
        sa.CheckConstraint(
            "state IN ('idle', 'running', 'paused', 'completed', 'failed', 'stopped')",
            name=op.f("ck_simulation_runs_state_label"),
        ),
        sa.CheckConstraint(
            "total_measurements >= 0 AND processed_measurements >= 0 AND "
            "scored_measurements >= 0 AND skipped_measurements >= 0 AND "
            "anomaly_count >= 0 AND incident_count >= 0",
            name=op.f("ck_simulation_runs_nonnegative_counts"),
        ),
        sa.ForeignKeyConstraint(
            ["source_run_id"], ["pipeline_runs.id"],
            name=op.f("fk_simulation_runs_source_run_id_pipeline_runs"), ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulation_runs")),
    )
    op.create_index(
        "uq_simulation_runs_single_running", "simulation_runs", ["state"], unique=True,
        postgresql_where=sa.text("state = 'running'"),
    )

    op.create_table(
        "simulation_run_buildings",
        sa.Column("simulation_run_id", sa.Integer(), nullable=False),
        sa.Column("building_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["building_id"], ["buildings.building_id"],
            name=op.f("fk_simulation_run_buildings_building_id_buildings"), ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["simulation_run_id"], ["simulation_runs.id"],
            name=op.f("fk_simulation_run_buildings_simulation_run_id_simulation_runs"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("simulation_run_id", "building_id", name=op.f("pk_simulation_run_buildings")),
    )

    op.create_table(
        "simulation_scores",
        sa.Column("simulation_run_id", sa.Integer(), nullable=False),
        sa.Column("building_id", sa.Integer(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=False), nullable=False),
        sa.Column("score", sa.Float(precision=53), nullable=False),
        sa.CheckConstraint("score >= 0 AND score <= 1", name=op.f("ck_simulation_scores_probability_range")),
        sa.ForeignKeyConstraint(
            ["simulation_run_id", "building_id"],
            ["simulation_run_buildings.simulation_run_id", "simulation_run_buildings.building_id"],
            name=op.f("fk_simulation_scores_simulation_run_id_simulation_run_buildings"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("simulation_run_id", "building_id", "ts", name=op.f("pk_simulation_scores")),
    )
    op.create_index(
        "ix_simulation_scores_run_ts", "simulation_scores",
        ["simulation_run_id", "ts", "building_id"], unique=False,
    )

    op.create_table(
        "simulation_incidents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("simulation_run_id", sa.Integer(), nullable=False),
        sa.Column("site_id", sa.Integer(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=False), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=False), nullable=False),
        sa.Column("duration_hours", sa.Float(precision=53), nullable=False),
        sa.Column("n_events", sa.Integer(), nullable=False),
        sa.Column("n_buildings", sa.Integer(), nullable=False),
        sa.Column("total_event_hours", sa.Float(precision=53), nullable=False),
        sa.Column("max_score", sa.Float(precision=53), nullable=True),
        sa.Column("priority_points", sa.Integer(), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("is_partial", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint("period_start <= period_end", name=op.f("ck_simulation_incidents_period_order")),
        sa.CheckConstraint(
            "priority IN ('faible', 'moyenne', 'haute')",
            name=op.f("ck_simulation_incidents_priority_label"),
        ),
        sa.ForeignKeyConstraint(
            ["simulation_run_id"], ["simulation_runs.id"],
            name=op.f("fk_simulation_incidents_simulation_run_id_simulation_runs"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulation_incidents")),
        sa.UniqueConstraint(
            "simulation_run_id", "id",
            name=op.f("uq_simulation_incidents_simulation_run_id_id"),
        ),
    )
    op.create_index(
        "ix_simulation_incidents_run_site_period_start", "simulation_incidents",
        ["simulation_run_id", "site_id", "period_start"], unique=False,
    )

    op.create_table(
        "simulation_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("simulation_run_id", sa.Integer(), nullable=False),
        sa.Column("incident_id", sa.Integer(), nullable=True),
        sa.Column("building_id", sa.Integer(), nullable=False),
        sa.Column("site_id", sa.Integer(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=False), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=False), nullable=False),
        sa.Column("peak_time", sa.DateTime(timezone=False), nullable=False),
        sa.Column("duration_hours", sa.Float(precision=53), nullable=False),
        sa.Column("scored_hours", sa.Integer(), nullable=False),
        sa.Column("missing_hours", sa.Float(precision=53), nullable=False),
        sa.Column("anomalous_hours", sa.Integer(), nullable=False),
        sa.Column("seed_hours", sa.Integer(), nullable=False),
        sa.Column("max_score", sa.Float(precision=53), nullable=False),
        sa.Column("mean_score", sa.Float(precision=53), nullable=False),
        sa.Column("ratio_min", sa.Float(precision=53), nullable=True),
        sa.Column("ratio_mean", sa.Float(precision=53), nullable=True),
        sa.Column("ratio_max", sa.Float(precision=53), nullable=True),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("priority_points", sa.Integer(), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("is_partial", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint("period_start <= period_end", name=op.f("ck_simulation_events_period_order")),
        sa.CheckConstraint(
            "priority IN ('faible', 'moyenne', 'haute')",
            name=op.f("ck_simulation_events_priority_label"),
        ),
        sa.ForeignKeyConstraint(
            ["building_id"], ["buildings.building_id"],
            name=op.f("fk_simulation_events_building_id_buildings"), ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["simulation_run_id", "incident_id"],
            ["simulation_incidents.simulation_run_id", "simulation_incidents.id"],
            name=op.f("fk_simulation_events_simulation_run_id_simulation_incidents"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["simulation_run_id"], ["simulation_runs.id"],
            name=op.f("fk_simulation_events_simulation_run_id_simulation_runs"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulation_events")),
        sa.UniqueConstraint(
            "simulation_run_id", "building_id", "period_start",
            name=op.f("uq_simulation_events_simulation_run_id_building_id_period_start"),
        ),
    )
    op.create_index(
        "ix_simulation_events_run_building_period_start", "simulation_events",
        ["simulation_run_id", "building_id", "period_start"], unique=False,
    )
    op.create_index("ix_simulation_events_run_site", "simulation_events", ["simulation_run_id", "site_id"], unique=False)


def _refuse_if_data_would_be_lost() -> None:
    if context.is_offline_mode() or os.environ.get("ALLOW_DESTRUCTIVE_DOWNGRADE") == "1":
        return
    bind = op.get_bind()
    tables = ("simulation_events", "simulation_scores", "simulation_run_buildings",
              "simulation_incidents", "simulation_runs")
    filled = [table for table in tables
              if bind.execute(sa.text(f'SELECT EXISTS (SELECT 1 FROM "{table}")')).scalar()]
    if filled:
        raise RuntimeError(
            "Refusing to downgrade the simulation schema while it contains data: " + ", ".join(filled) +
            ". Nothing was changed. Set ALLOW_DESTRUCTIVE_DOWNGRADE=1 only for a development database."
        )


def downgrade() -> None:
    _refuse_if_data_would_be_lost()
    op.drop_index("ix_simulation_events_run_site", table_name="simulation_events")
    op.drop_index("ix_simulation_events_run_building_period_start", table_name="simulation_events")
    op.drop_table("simulation_events")
    op.drop_index("ix_simulation_incidents_run_site_period_start", table_name="simulation_incidents")
    op.drop_table("simulation_incidents")
    op.drop_index("ix_simulation_scores_run_ts", table_name="simulation_scores")
    op.drop_table("simulation_scores")
    op.drop_table("simulation_run_buildings")
    op.drop_index("uq_simulation_runs_single_running", table_name="simulation_runs")
    op.drop_table("simulation_runs")
