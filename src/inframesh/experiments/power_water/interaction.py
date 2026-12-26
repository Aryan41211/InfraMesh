"""Interaction analysis for power->water cascade parameters.

Investigates whether the effect of one parameter on water resilience
depends on the value of another parameter (parameter interaction).
Uses a 2x2 factorial design for the two influential parameters identified
by one-at-a-time sensitivity analysis:

* outage_time_seconds (outage start)
* repair_time_seconds (outage end / duration)

A full factorial design runs all 4 combinations. If the effect of one
parameter is the same at both levels of the other, there is no
interaction. If the effect differs, there is an interaction.

Each cell execution creates a canonical
:class:`~inframesh.experiments.run_record.ExperimentRunRecord` via the
shared experiment execution service, so interaction analysis cells are
durable and traceable across process restarts.

Design rules:
* Each cell runs the actual solver-backed experiment.
* Interaction effect = (effect of parameter A at level B1) - (effect of
  parameter A at level B2).
* Zero interaction means the parameters act additively.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
import uuid

from inframesh.experiments.identity import (
    STATUS_CREATED,
    build_identity,
    stable_hash,
)
from inframesh.experiments.reproducibility import (
    build_provenance,
    current_git_sha,
)
from inframesh.artifacts.service import ArtifactNotFoundError, register_artifact
from inframesh.experiments.run_service import (
    build_run_record,
    complete_run,
    fail_run,
    register_run,
    start_run,
)
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.sensitivity import _run_coupled_experiment


@dataclass
class InteractionCell:
    """One cell of the factorial design.

    Attributes:
        outage_hour: outage start time in hours.
        repair_hour: repair time in hours.
        water_resilience: coupled-mode water resilience score.
        run_id: canonical experiment run record identifier.
    """

    outage_hour: float
    repair_hour: float
    water_resilience: float
    run_id: Optional[str] = None


@dataclass
class InteractionAnalysis:
    """Results of a 2x2 interaction analysis.

    Attributes:
        cells: the four factorial cells.
        interaction_effect_outage: difference in outage effect between
            repair levels. Zero means no interaction.
        interaction_effect_repair: difference in repair effect between
            outage levels. Zero means no interaction.
        has_interaction: True if either interaction effect is
            non-negligible (|effect| > 0.01).
    """

    cells: list[InteractionCell]
    interaction_effect_outage: float
    interaction_effect_repair: float
    has_interaction: bool


def _cell(
    outage_hour: float,
    repair_hour: float,
) -> InteractionCell:
    """Run one cell of the factorial design.

    Creates a canonical ExperimentRunRecord for this cell execution via the
    shared experiment execution service.
    """
    config = ExperimentConfig(
        horizon_seconds=48 * 3600,
        outage_time_seconds=int(outage_hour * 3600),
        repair_time_seconds=int(repair_hour * 3600),
        seed=42,
    )

    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()
    config_hash = stable_hash(
        {
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
            "outage_time_seconds": config.outage_time_seconds,
            "repair_time_seconds": config.repair_time_seconds,
            "analysis_type": "interaction",
            "outage_hour": outage_hour,
            "repair_hour": repair_hour,
        }
    )
    benchmark_id = "interaction:analysis"
    scenario_id = f"interaction_outage{outage_hour}_repair{repair_hour}"

    run_id = f"run:benchmark:interaction:{uuid.uuid4()}"

    provenance = build_provenance(
        config={
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
            "outage_time_seconds": config.outage_time_seconds,
            "repair_time_seconds": config.repair_time_seconds,
            "analysis_type": "interaction",
            "outage_hour": outage_hour,
            "repair_hour": repair_hour,
        },
        inputs={},
        environment=None,
        rerun_command=None,
        entry_point=(
            "inframesh.experiments.power_water.interaction:_cell"
        ),
        identity=build_identity(
            benchmark_id=benchmark_id,
            scenario_id=scenario_id,
            policy_id=None,
            config_hash=config_hash,
            code_revision=code_revision,
            random_seed=config.seed,
            simulation_horizon_seconds=config.horizon_seconds,
            started_at_utc=started_at_utc,
            execution_status=STATUS_CREATED,
        ),
    )

    record = build_run_record(
        run_id=run_id,
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        config_hash=config_hash,
        random_seed=config.seed,
        horizon_seconds=config.horizon_seconds,
        macro_step_seconds=config.macro_step_seconds,
        scenario_hash=None,
        policy_id=None,
        code_revision=code_revision,
        working_tree_dirty=None,
        provenance=provenance,
        entry_point=(
            "inframesh.experiments.power_water.interaction:_cell"
        ),
        started_at_utc=started_at_utc,
    )

    register_run(record)
    start_run(run_id)

    completed_at_utc: Optional[str] = None
    error: Optional[str] = None
    resilience: Optional[float] = None

    try:
        resilience, _ = _run_coupled_experiment(config)
        completed_at_utc = datetime.now(timezone.utc).isoformat()
    except Exception as exc:  # noqa: BLE001 - cell boundary records failure
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        error = f"{type(exc).__name__}: {exc}"

    # Persist completion or failure.
    if error is not None:
        fail_run(
            run_id,
            completed_at_utc=completed_at_utc,
            failure_category="ExperimentExecutionError",
            error_message=error,
        )
    else:
        assert resilience is not None
        complete_run(
            run_id,
            completed_at_utc=completed_at_utc,
            metric_results={"water_resilience": resilience},
            artifact_hashes={},
        )

    # Register provenance artefact with canonical run record.
    output_dir = Path("outputs/power_water")
    provenance_path = os.path.join(
        output_dir,
        f"interaction_outage{outage_hour}_repair{repair_hour}_provenance.json",
    )
    provenance_content = json.dumps(
        {
            "scenario_id": scenario_id,
            "outage_hour": outage_hour,
            "repair_hour": repair_hour,
            "water_resilience": resilience,
            "run_id": run_id,
        },
        indent=2,
    ).encode("utf-8")
    try:
        register_artifact(
            run_id=run_id,
            logical_name=f"interaction_outage{outage_hour}_repair{repair_hour}_provenance.json",
            content=provenance_content,
            media_type="application/json",
            artifact_type="provenance",
            config_hash=config_hash,
            code_revision=code_revision,
            random_seed=config.seed,
            metric_version=None,
            source_pathway="interaction",
            storage_root=output_dir,
        )
    except ArtifactNotFoundError:
        # Run may not exist during testing.
        pass

    return InteractionCell(
        outage_hour=outage_hour,
        repair_hour=repair_hour,
        water_resilience=resilience if resilience is not None else 0.0,
        run_id=run_id,
    )


def run_interaction_analysis() -> InteractionAnalysis:
    """Run a 2x2 factorial interaction analysis.

    Levels:
    * Outage start: 6 h (baseline) vs 12 h (later start, shorter outage)
    * Repair time: 18 h (earlier repair, shorter outage) vs 36 h (later
      repair, longer outage)

    Returns:
        An InteractionAnalysis with the four cells and interaction effects.
    """
    # Cell (outage=6h, repair=18h): short outage (12h)
    c00 = _cell(6.0, 18.0)
    # Cell (outage=6h, repair=36h): long outage (30h)
    c01 = _cell(6.0, 36.0)
    # Cell (outage=12h, repair=18h): very short outage (6h)
    c10 = _cell(12.0, 18.0)
    # Cell (outage=12h, repair=36h): medium outage (24h)
    c11 = _cell(12.0, 36.0)

    cells = [c00, c01, c10, c11]

    # Effect of outage start at repair=18h: c10 - c00
    outage_effect_at_repair18 = c10.water_resilience - c00.water_resilience
    # Effect of outage start at repair=36h: c11 - c01
    outage_effect_at_repair36 = c11.water_resilience - c01.water_resilience
    interaction_effect_outage = (
        outage_effect_at_repair18 - outage_effect_at_repair36
    )

    # Effect of repair at outage=6h: c01 - c00
    repair_effect_at_outage6 = c01.water_resilience - c00.water_resilience
    # Effect of repair at outage=12h: c11 - c10
    repair_effect_at_outage12 = c11.water_resilience - c10.water_resilience
    interaction_effect_repair = (
        repair_effect_at_outage6 - repair_effect_at_outage12
    )

    has_interaction = (
        abs(interaction_effect_outage) > 0.01
        or abs(interaction_effect_repair) > 0.01
    )

    return InteractionAnalysis(
        cells=cells,
        interaction_effect_outage=interaction_effect_outage,
        interaction_effect_repair=interaction_effect_repair,
        has_interaction=has_interaction,
    )


def format_report(analysis: InteractionAnalysis) -> str:
    """Format a human-readable interaction analysis report."""
    lines = [
        "=" * 70,
        "PARAMETER INTERACTION ANALYSIS: OUTAGE START x REPAIR TIME",
        "=" * 70,
        "",
        "2x2 factorial design on coupled-mode water resilience.",
        "Levels: outage start (6h vs 12h), repair time (18h vs 36h).",
        "",
        f"{'Outage (h)':<12} {'Repair (h)':<12} {'Outage (h)':<12} {'Resilience':>12}",
        "-" * 70,
    ]
    for cell in analysis.cells:
        lines.append(
            f"{cell.outage_hour:<12.0f} {cell.repair_hour:<12.0f} "
            f"{cell.repair_hour - cell.outage_hour:<12.0f} "
            f"{cell.water_resilience:>12.4f}"
        )
    lines.extend(
        [
            "",
            "Interaction effects:",
            f"  Outage start effect at repair=18h: "
            f"{analysis.cells[2].water_resilience - analysis.cells[0].water_resilience:+.4f}",
            f"  Outage start effect at repair=36h: "
            f"{analysis.cells[3].water_resilience - analysis.cells[1].water_resilience:+.4f}",
            f"  Interaction (outage): {analysis.interaction_effect_outage:+.4f}",
            f"  Repair effect at outage=6h: "
            f"{analysis.cells[1].water_resilience - analysis.cells[0].water_resilience:+.4f}",
            f"  Repair effect at outage=12h: "
            f"{analysis.cells[3].water_resilience - analysis.cells[2].water_resilience:+.4f}",
            f"  Interaction (repair): {analysis.interaction_effect_repair:+.4f}",
            "",
            f"Has interaction: {analysis.has_interaction}",
            "",
            "Interpretation:",
            "  If |interaction| ≈ 0, parameters act additively (no interaction).",
            "  If |interaction| > 0, the effect of one parameter depends on",
            "  the level of the other (interaction present).",
        ]
    )
    return "\n".join(lines)
