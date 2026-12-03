"""initial schema

Creates the 8 tables of the application: pipeline_runs, buildings, hourly_readings, incidents, events,
event_evidence, explanations, explanation_sources. Schema only: no data is inserted (Phase 3 data is loaded
by backend.app.ingestion.cli, a separate step).

Revision ID: 0001
Revises:
Create Date: 2026-11-23
"""
import os
from collections.abc import Sequence

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('buildings',
    sa.Column('building_id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('site_id', sa.Integer(), nullable=True),
    sa.Column('primary_use', sa.Text(), nullable=True),
    sa.Column('square_feet', sa.Integer(), nullable=True),
    sa.Column('year_built', sa.Integer(), nullable=True),
    sa.Column('floor_count', sa.Integer(), nullable=True),
    sa.PrimaryKeyConstraint('building_id', name=op.f('pk_buildings'))
    )
    op.create_index(op.f('ix_buildings_site_id'), 'buildings', ['site_id'], unique=False)
    op.create_table('pipeline_runs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('label', sa.String(length=100), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('model', sa.Text(), nullable=True),
    sa.Column('threshold', sa.Float(precision=53), nullable=True),
    sa.Column('continue_threshold', sa.Float(precision=53), nullable=True),
    sa.Column('max_gap_hours', sa.Integer(), nullable=True),
    sa.Column('evidence_schema_version', sa.String(length=20), nullable=True),
    sa.Column('rules', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('source_info', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_pipeline_runs')),
    sa.UniqueConstraint('label', name=op.f('uq_pipeline_runs_label'))
    )
    op.create_index('uq_pipeline_runs_single_active', 'pipeline_runs', ['is_active'], unique=True, postgresql_where=sa.text('is_active'))
    op.create_table('hourly_readings',
    sa.Column('run_id', sa.Integer(), nullable=False),
    sa.Column('building_id', sa.Integer(), nullable=False),
    sa.Column('ts', sa.DateTime(), nullable=False),
    sa.Column('meter_reading', sa.Float(precision=53), nullable=False),
    sa.Column('mediane_ref', sa.Float(precision=53), nullable=True),
    sa.Column('expected_reading', sa.Float(precision=53), nullable=True),
    sa.Column('score', sa.Float(precision=53), nullable=True),
    sa.ForeignKeyConstraint(['building_id'], ['buildings.building_id'], name=op.f('fk_hourly_readings_building_id_buildings')),
    sa.ForeignKeyConstraint(['run_id'], ['pipeline_runs.id'], name=op.f('fk_hourly_readings_run_id_pipeline_runs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('run_id', 'building_id', 'ts', name=op.f('pk_hourly_readings'))
    )
    op.create_table('incidents',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('run_id', sa.Integer(), nullable=False),
    sa.Column('export_incident_id', sa.Integer(), nullable=False),
    sa.Column('site_id', sa.Integer(), nullable=False),
    sa.Column('start', sa.DateTime(), nullable=False),
    sa.Column('end', sa.DateTime(), nullable=False),
    sa.Column('n_events', sa.Integer(), nullable=False),
    sa.Column('n_buildings', sa.Integer(), nullable=False),
    sa.Column('total_event_hours', sa.Float(precision=53), nullable=False),
    sa.Column('duration_hours', sa.Float(precision=53), nullable=False),
    sa.Column('max_score', sa.Float(precision=53), nullable=True),
    sa.Column('site_share_affected', sa.Float(precision=53), nullable=True),
    sa.Column('main_event_export_id', sa.Integer(), nullable=False),
    sa.Column('main_category', sa.Text(), nullable=True),
    sa.Column('priority_points', sa.Integer(), nullable=False),
    sa.Column('priority', sa.String(length=20), nullable=False),
    sa.CheckConstraint("priority IN ('faible', 'moyenne', 'haute')", name=op.f('ck_incidents_priority_label')),
    sa.ForeignKeyConstraint(['run_id'], ['pipeline_runs.id'], name=op.f('fk_incidents_run_id_pipeline_runs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_incidents')),
    sa.UniqueConstraint('run_id', 'export_incident_id', name=op.f('uq_incidents_run_id_export_incident_id'))
    )
    op.create_index('ix_incidents_run_priority', 'incidents', ['run_id', 'priority_points'], unique=False)
    op.create_index('ix_incidents_run_site_start', 'incidents', ['run_id', 'site_id', 'start'], unique=False)
    op.create_table('events',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('run_id', sa.Integer(), nullable=False),
    sa.Column('export_event_id', sa.Integer(), nullable=False),
    sa.Column('building_id', sa.Integer(), nullable=False),
    sa.Column('incident_id', sa.Integer(), nullable=False),
    sa.Column('site_id', sa.Integer(), nullable=False),
    sa.Column('primary_use', sa.Text(), nullable=True),
    sa.Column('start', sa.DateTime(), nullable=False),
    sa.Column('end', sa.DateTime(), nullable=False),
    sa.Column('peak_time', sa.DateTime(), nullable=False),
    sa.Column('duration_hours', sa.Float(precision=53), nullable=False),
    sa.Column('scored_hours', sa.Integer(), nullable=False),
    sa.Column('missing_hours', sa.Float(precision=53), nullable=False),
    sa.Column('anomalous_hours', sa.Integer(), nullable=False),
    sa.Column('seed_hours', sa.Integer(), nullable=False),
    sa.Column('max_score', sa.Float(precision=53), nullable=False),
    sa.Column('mean_score', sa.Float(precision=53), nullable=False),
    sa.Column('ratio_min', sa.Float(precision=53), nullable=True),
    sa.Column('ratio_mean', sa.Float(precision=53), nullable=True),
    sa.Column('ratio_max', sa.Float(precision=53), nullable=True),
    sa.Column('peak_meter_reading', sa.Float(precision=53), nullable=False),
    sa.Column('peak_mediane_ref', sa.Float(precision=53), nullable=False),
    sa.Column('peak_expected_reading', sa.Float(precision=53), nullable=True),
    sa.Column('reading_range', sa.Float(precision=53), nullable=False),
    sa.Column('cat_duree', sa.String(length=40), nullable=False),
    sa.Column('cat_forme', sa.String(length=40), nullable=False),
    sa.Column('cat_portee', sa.String(length=40), nullable=False),
    sa.Column('cat_moment', sa.String(length=40), nullable=False),
    sa.Column('flat_reading', sa.Boolean(), nullable=False),
    sa.Column('category', sa.Text(), nullable=False),
    sa.Column('site_buildings_affected', sa.Integer(), nullable=False),
    sa.Column('site_share_affected', sa.Float(precision=53), nullable=False),
    sa.Column('priority_points', sa.Integer(), nullable=False),
    sa.Column('priority', sa.String(length=20), nullable=False),
    sa.Column('priority_reasons', sa.Text(), nullable=False),
    sa.Column('points_shape', sa.Integer(), nullable=False),
    sa.Column('points_duration', sa.Integer(), nullable=False),
    sa.Column('points_scope', sa.Integer(), nullable=False),
    sa.Column('points_score', sa.Integer(), nullable=False),
    sa.Column('points_constant', sa.Integer(), nullable=False),
    sa.CheckConstraint("cat_duree IN ('ponctuelle', 'courte', 'soutenue')", name=op.f('ck_events_cat_duree_label')),
    sa.CheckConstraint("cat_forme IN ('arrêt complet', 'chute profonde', 'baisse partielle', 'pic', 'écart modéré', 'indéterminée')", name=op.f('ck_events_cat_forme_label')),
    sa.CheckConstraint("cat_moment IN ('sur plusieurs jours', 'week-end', 'nuit', 'journée de semaine')", name=op.f('ck_events_cat_moment_label')),
    sa.CheckConstraint("cat_portee IN ('majorité du site', 'plusieurs bâtiments', 'propre au bâtiment')", name=op.f('ck_events_cat_portee_label')),
    sa.CheckConstraint("priority IN ('faible', 'moyenne', 'haute')", name=op.f('ck_events_priority_label')),
    sa.CheckConstraint('points_shape + points_duration + points_scope + points_score + points_constant = priority_points', name=op.f('ck_events_points_add_up')),
    sa.ForeignKeyConstraint(['building_id'], ['buildings.building_id'], name=op.f('fk_events_building_id_buildings')),
    sa.ForeignKeyConstraint(['incident_id'], ['incidents.id'], name=op.f('fk_events_incident_id_incidents'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['run_id'], ['pipeline_runs.id'], name=op.f('fk_events_run_id_pipeline_runs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_events')),
    sa.UniqueConstraint('run_id', 'building_id', 'start', name=op.f('uq_events_run_id_building_id_start')),
    sa.UniqueConstraint('run_id', 'export_event_id', name=op.f('uq_events_run_id_export_event_id'))
    )
    op.create_index('ix_events_incident', 'events', ['incident_id'], unique=False)
    op.create_index('ix_events_run_building_start', 'events', ['run_id', 'building_id', 'start'], unique=False)
    op.create_index('ix_events_run_priority', 'events', ['run_id', 'priority'], unique=False)
    op.create_index('ix_events_run_site', 'events', ['run_id', 'site_id'], unique=False)
    op.create_table('event_evidence',
    sa.Column('event_id', sa.Integer(), nullable=False),
    sa.Column('schema_version', sa.String(length=20), nullable=False),
    sa.Column('evidence', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_event_evidence_event_id_events'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('event_id', name=op.f('pk_event_evidence'))
    )
    op.create_table('explanations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('event_id', sa.Integer(), nullable=False),
    sa.Column('language', sa.String(length=10), nullable=False),
    sa.Column('prompt_version', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('content', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('model', sa.Text(), nullable=True),
    sa.Column('input_tokens', sa.Integer(), nullable=True),
    sa.Column('output_tokens', sa.Integer(), nullable=True),
    sa.Column('total_tokens', sa.Integer(), nullable=True),
    sa.Column('latency_seconds', sa.Float(precision=53), nullable=True),
    sa.Column('issues', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('retrieval_query', sa.Text(), nullable=True),
    sa.Column('retrieval_note', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('ok', 'ok_with_issues', 'provider_error', 'validation_error')", name=op.f('ck_explanations_status_label')),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_explanations_event_id_events'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_explanations')),
    sa.UniqueConstraint('event_id', 'language', 'prompt_version', name=op.f('uq_explanations_event_id_language_prompt_version'))
    )
    op.create_table('explanation_sources',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('explanation_id', sa.Integer(), nullable=False),
    sa.Column('rank', sa.Integer(), nullable=False),
    sa.Column('chunk_id', sa.Text(), nullable=False),
    sa.Column('doc_id', sa.Text(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('url', sa.Text(), nullable=True),
    sa.Column('page', sa.Integer(), nullable=False),
    sa.Column('score', sa.Float(precision=53), nullable=False),
    sa.Column('excerpt', sa.Text(), nullable=True),
    sa.Column('cited', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.ForeignKeyConstraint(['explanation_id'], ['explanations.id'], name=op.f('fk_explanation_sources_explanation_id_explanations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_explanation_sources'))
    )
    op.create_index(op.f('ix_explanation_sources_explanation_id'), 'explanation_sources', ['explanation_id'], unique=False)


# Drop order: children before parents. Indexes are dropped with their table.
_DROP_ORDER = ("explanation_sources", "explanations", "event_evidence", "events", "incidents",
               "hourly_readings", "pipeline_runs", "buildings")


def _refuse_if_data_would_be_lost() -> None:
    """Going back before the initial schema deletes every table, so it is refused while they hold data.

    Set ALLOW_DESTRUCTIVE_DOWNGRADE=1 to do it on purpose (a development database). The check and the
    drops run in one transaction: when it refuses, nothing has changed.
    """
    if context.is_offline_mode() or os.environ.get("ALLOW_DESTRUCTIVE_DOWNGRADE") == "1":
        return
    bind = op.get_bind()
    filled = [t for t in _DROP_ORDER if bind.execute(sa.text(f'SELECT EXISTS (SELECT 1 FROM "{t}")')).scalar()]
    if filled:
        raise RuntimeError(
            "Refusing to downgrade the initial schema: these tables contain data: " + ", ".join(filled) + ". "
            "Nothing was changed. If you really want to delete them (development database only), "
            "set ALLOW_DESTRUCTIVE_DOWNGRADE=1 and run the command again.")


def downgrade() -> None:
    _refuse_if_data_would_be_lost()
    for table in _DROP_ORDER:
        op.drop_table(table)
