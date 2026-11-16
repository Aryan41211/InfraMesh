"""add_dataset_fields

Revision ID: 7879a0d18eb8
Revises: 0001_initial
Create Date: 2026-11-17 03:16:34.401852

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite


# revision identifiers, used by Alembic.
revision: str = '7879a0d18eb8'
down_revision: Union[str, Sequence[str], None] = '0001_initial'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'simulation_runs',
        sa.Column('dataset_ids', sqlite.JSON(), nullable=True),
    )
    op.add_column(
        'simulation_runs',
        sa.Column('dataset_hashes', sqlite.JSON(), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('simulation_runs', 'dataset_hashes')
    op.drop_column('simulation_runs', 'dataset_ids')
