"""add_artefact_manifest

Revision ID: a377d48c8bb9
Revises: 7879a0d18eb8
Create Date: 2026-11-17 03:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite


# revision identifiers, used by Alembic.
revision: str = 'a377d48c8bb9'
down_revision: Union[str, Sequence[str], None] = '7879a0d18eb8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'simulation_runs',
        sa.Column('artefact_manifest', sqlite.JSON(), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('simulation_runs', 'artefact_manifest')
