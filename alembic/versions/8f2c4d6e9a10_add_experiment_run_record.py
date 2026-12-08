"""add experiment run record

Revision ID: 8f2c4d6e9a10
Revises: a377d48c8bb9
Create Date: 2026-12-08 00:00:00.000000

Adds the canonical experiment run evidence table and an append-only lifecycle
transition table (P11-R1). This migration is additive: no existing table or
column is modified, so historical simulation runs remain readable.

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8f2c4d6e9a10'
down_revision: Union[str, Sequence[str], None] = 'a377d48c8bb9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create canonical run-record and lifecycle-transition tables."""
    op.create_table(
        'experiment_runs',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('record_schema_version', sa.Integer(), nullable=False),
        sa.Column('run_id', sa.String(), nullable=False),
        sa.Column('campaign_id', sa.String(), nullable=True),
        sa.Column('benchmark_id', sa.String(), nullable=False),
        sa.Column('benchmark_version', sa.String(), nullable=True),
        sa.Column('scenario_id', sa.String(), nullable=False),
        sa.Column('scenario_hash', sa.String(), nullable=True),
        sa.Column('policy_id', sa.String(), nullable=True),
        sa.Column('metric_version', sa.String(), nullable=False),
        sa.Column('config_hash', sa.String(), nullable=False),
        sa.Column('code_revision', sa.String(), nullable=True),
        sa.Column('working_tree_dirty', sa.Boolean(), nullable=True),
        sa.Column('random_seed', sa.Integer(), nullable=True),
        sa.Column('horizon_seconds', sa.Integer(), nullable=False),
        sa.Column('macro_step_seconds', sa.Integer(), nullable=True),
        sa.Column('dependency_config_hash', sa.String(), nullable=True),
        sa.Column('resource_constraints_hash', sa.String(), nullable=True),
        sa.Column('input_dataset_hashes', sa.JSON(), nullable=False),
        sa.Column('solver_versions', sa.JSON(), nullable=False),
        sa.Column('package_versions', sa.JSON(), nullable=False),
        sa.Column('execution_status', sa.String(), nullable=False),
        sa.Column('started_at_utc', sa.String(), nullable=False),
        sa.Column('completed_at_utc', sa.String(), nullable=True),
        sa.Column('failure_category', sa.String(), nullable=True),
        sa.Column('error_message', sa.String(), nullable=True),
        sa.Column('metric_results', sa.JSON(), nullable=False),
        sa.Column('service_curve_refs', sa.JSON(), nullable=False),
        sa.Column('artifact_hashes', sa.JSON(), nullable=False),
        sa.Column('manifest_hash', sa.String(), nullable=True),
        sa.Column('rerun_command', sa.String(), nullable=True),
        sa.Column('entry_point', sa.String(), nullable=True),
        sa.Column('provenance_schema_version', sa.Integer(), nullable=False),
        sa.Column('model_schema_version', sa.String(), nullable=False),
        sa.Column('provenance', sa.JSON(), nullable=False),
        sa.Column('field_states', sa.JSON(), nullable=False),
        sa.Column('retry_of_run_id', sa.String(), nullable=True),
        sa.Column('attempt', sa.Integer(), nullable=False),
        sa.Column('created_at_utc', sa.DateTime(), nullable=False),
        sa.Column('updated_at_utc', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_experiment_runs_run_id', 'experiment_runs', ['run_id'], unique=True)
    op.create_index('ix_experiment_runs_campaign_id', 'experiment_runs', ['campaign_id'], unique=False)
    op.create_index(
        'ix_experiment_runs_execution_status',
        'experiment_runs',
        ['execution_status'],
        unique=False,
    )
    op.create_index(
        'ix_experiment_runs_retry_of_run_id',
        'experiment_runs',
        ['retry_of_run_id'],
        unique=False,
    )

    op.create_table(
        'experiment_run_transitions',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('run_id', sa.String(), nullable=False),
        sa.Column('from_status', sa.String(), nullable=True),
        sa.Column('to_status', sa.String(), nullable=False),
        sa.Column('reason', sa.String(), nullable=True),
        sa.Column('occurred_at_utc', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'ix_experiment_run_transitions_run_id',
        'experiment_run_transitions',
        ['run_id'],
        unique=False,
    )


def downgrade() -> None:
    """Drop the canonical run-record tables (data loss is explicit)."""
    op.drop_index(
        'ix_experiment_run_transitions_run_id',
        table_name='experiment_run_transitions',
    )
    op.drop_table('experiment_run_transitions')
    op.drop_index('ix_experiment_runs_retry_of_run_id', table_name='experiment_runs')
    op.drop_index('ix_experiment_runs_execution_status', table_name='experiment_runs')
    op.drop_index('ix_experiment_runs_campaign_id', table_name='experiment_runs')
    op.drop_index('ix_experiment_runs_run_id', table_name='experiment_runs')
    op.drop_table('experiment_runs')
