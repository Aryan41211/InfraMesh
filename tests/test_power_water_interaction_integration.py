"""Solver-backed integration test for experiments/power_water/interaction.py.

Runs the actual 2x2 factorial interaction analysis (4 solver-backed
experiment runs) to validate parameter interaction end to end.
"""

from __future__ import annotations

from inframesh.experiments.power_water.interaction import run_interaction_analysis


def test_interaction_analysis_solver_backed():
    """2x2 factorial interaction analysis runs end to end with actual
    solvers.

    Verifies that:
    * All 4 cells produce results.
    * Resilience values are in [0, 1].
    * Interaction effects are computed.
    * The has_interaction flag is set.
    """
    analysis = run_interaction_analysis()

    assert len(analysis.cells) == 4

    # All cells have resilience in [0, 1].
    for cell in analysis.cells:
        assert 0.0 <= cell.water_resilience <= 1.0

    # Interaction effects are computed (finite numbers).
    import math

    assert math.isfinite(analysis.interaction_effect_outage)
    assert math.isfinite(analysis.interaction_effect_repair)

    # has_interaction is a boolean.
    assert isinstance(analysis.has_interaction, bool)

    # The baseline cell (outage=6h, repair=30h) is not in the factorial
    # design, but cells should bracket it.
    outage_durations = [
        cell.repair_hour - cell.outage_hour for cell in analysis.cells
    ]
    assert min(outage_durations) <= 24.0 <= max(outage_durations)
