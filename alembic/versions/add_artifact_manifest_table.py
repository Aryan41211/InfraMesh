"""add artifact_manifest table

Revision ID: add_artifact_manifest_table
Revises: 8f2c4d6e9a10
Create Date: 2026-12-13 00:00:00.000000

Adds the canonical artifact manifest table (P11-R3). Each row records one
experiment artifact: identity, storage location, integrity hash, size,
provenance, and verification status. The (run_id, logical_name) uniqueness
constraint prevents silent overwrite of registered artifacts.

This migration is additive: no existing table or column is modified, so
historical experiment runs and simulation runs remain readable.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite


# revision identifiers, used by Alembic.
revision: str = 'add_artifact_manifest_table'
down_revision: Union[str, Sequence[str], None] = '8f2c4d6e9a10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the artifact_manifest table."""
    op.create_table(
        'artifact_manifest',
        sa.Column('artifact_id', sa.String(), nullable=False),
        sa.Column('run_id', sa.String(), nullable=False),
        sa.Column('campaign_id', sa.String(), nullable=True, index=True),
        sa.Column('artifact_type', sa.String(), nullable=False),
        sa.Column('logical_name', sa.String(), nullable=False),
        sa.Column('storage_path', sa.String(), nullable=False),
        sa.Column('media_type', sa.String(), nullable=False),
        sa.Column('size_bytes', sa.Integer(), nullable=True),
        sa.Column('sha256_hash', sa.String(), nullable=False),
        sa.Column('hash_algorithm', sa.String(), nullable=False, server_default='sha256'),
        sa.Column('created_at_utc', sa.DateTime(), nullable=False),
        sa.Column('integrity_status', sa.String(), nullable=False, server_default='verified'),
        sa.Column('config_hash', sa.String(), nullable=True),
        sa.Column('code_revision', sa.String(), nullable=True),
        sa.Column('random_seed', sa.Integer(), nullable=True),
        sa.Column('metric_version', sa.String(), nullable=True),
        sa.Column('source_pathway', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ['run_id'], ['experiment_runs.run_id'], ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('artifact_id'),
        sa.UniqueConstraint(
            'run_id', 'logical_name',
            name='uq_artifact_manifest_run_logical_name',
        ),
    )
    op.create_index(
        'ix_artifact_manifest_run_id', 'artifact_manifest', ['run_id'], unique=False
    )
    op.create_index(
        'ix_artifact_manifest_campaign_id',
        'artifact_manifest',
        ['campaign_id'],
        unique=False,
    )
    op.create_index(
        'ix_artifact_manifest_integrity_status',
        'artifact_manifest',
        ['integrity_status'],
        unique=False,
    )


def downgrade() -> None:
    """Drop the artifact_manifest table (data loss is explicit)."""
    op.drop_index(
        'ix_artifact_manifest_integrity_status', table_name='artifact_manifest'
    )
    op.drop_index(
        'ix_artifact_manifest_campaign_id', table_name='artifact_manifest'
    )
    op.drop_index(
        'ix_artifact_manifest_run_id', table_name='artifact_manifest'
    )
    op.drop_constraint(
        'uq_artifact_manifest_run_logical_name',
        table_name='artifact_manifest',
        type_='unique',
    )
    op.drop_table('artifact_manifest')
