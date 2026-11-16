"""initial

Revision ID: 0001_initial
Revises: 
Create Date: 2026-11-17 03:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0001_initial'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "adapters",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("solver_name", sa.String(), nullable=False),
        sa.Column("domain", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("port_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at_utc",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(op.f("ix_adapters_name"), "adapters", ["name"], unique=True)

    op.create_table(
        "assets",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("asset_id", sa.String(), nullable=False),
        sa.Column("domain", sa.String(), nullable=False),
        sa.Column("asset_type", sa.String(), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("provenance", sa.String(), nullable=False),
        sa.Column("source_dataset", sa.String(), nullable=True),
        sa.Column("source_native_id", sa.String(), nullable=True),
        sa.Column("properties", sa.JSON(), nullable=False),
        sa.Column(
            "created_at_utc",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id"),
    )
    op.create_index(op.f("ix_assets_asset_id"), "assets", ["asset_id"], unique=True)

    op.create_table(
        "scenarios",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("scenario_id", sa.String(), nullable=False),
        sa.Column("version", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("events", sa.JSON(), nullable=False),
        sa.Column("horizon_seconds", sa.Float(), nullable=False),
        sa.Column("macro_step_seconds", sa.Float(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=True),
        sa.Column("provenance", sa.String(), nullable=False),
        sa.Column(
            "created_at_utc",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scenario_id"),
    )
    op.create_index(op.f("ix_scenarios_scenario_id"), "scenarios", ["scenario_id"], unique=True)

    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("scenario_id", sa.String(), nullable=False),
        sa.Column("scenario_version", sa.String(), nullable=False),
        sa.Column("scenario_hash", sa.String(), nullable=False),
        sa.Column("model_schema_version", sa.String(), nullable=False),
        sa.Column("adapter_versions", sa.JSON(), nullable=True),
        sa.Column("solver_versions", sa.JSON(), nullable=True),
        sa.Column("coordinator_version", sa.String(), nullable=False),
        sa.Column("configuration_hash", sa.String(), nullable=True),
        sa.Column("seed", sa.Integer(), nullable=True),
        sa.Column("simulation_start_time", sa.Float(), nullable=False),
        sa.Column("simulation_end_time", sa.Float(), nullable=False),
        sa.Column("macro_step_seconds", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("error_class", sa.String(), nullable=True),
        sa.Column("dependency_evaluations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_ports", sa.JSON(), nullable=True),
        sa.Column("ports_reduced_availability", sa.JSON(), nullable=True),
        sa.Column("coupling_evaluations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("coupling_definitions", sa.JSON(), nullable=True),
        sa.Column("service_history", sa.JSON(), nullable=True),
        sa.Column("unconsumed_coupling_conditions", sa.JSON(), nullable=True),
        sa.Column("condition_application_results", sa.JSON(), nullable=True),
        sa.Column("condition_summary", sa.JSON(), nullable=True),
        sa.Column("manifest_schema_version", sa.String(), nullable=False),
        sa.Column("manifest_hash", sa.String(), nullable=True),
        sa.Column(
            "created_at_utc",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id"),
    )
    op.create_index(op.f("ix_simulation_runs_run_id"), "simulation_runs", ["run_id"], unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_simulation_runs_run_id"), table_name="simulation_runs")
    op.drop_table("simulation_runs")
    op.drop_index(op.f("ix_scenarios_scenario_id"), table_name="scenarios")
    op.drop_table("scenarios")
    op.drop_index(op.f("ix_assets_asset_id"), table_name="assets")
    op.drop_table("assets")
    op.drop_index(op.f("ix_adapters_name"), table_name="adapters")
    op.drop_table("adapters")
