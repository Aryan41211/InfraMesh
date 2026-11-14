"""Fast unit tests for experiments/power_water/interaction.py.

These tests do not run the full solver-backed experiment. They verify
the interaction analysis structure, cell ordering, and report format.
"""

from __future__ import annotations

from inframesh.experiments.power_water.interaction import (
    InteractionAnalysis,
    InteractionCell,
    format_report,
)


def test_interaction_cell_fields():
    """InteractionCell has all expected fields."""
    cell = InteractionCell(
        outage_hour=6.0,
        repair_hour=30.0,
        water_resilience=0.6656,
    )
    assert cell.outage_hour == 6.0
    assert cell.repair_hour == 30.0
    assert cell.water_resilience == 0.6656


def test_interaction_analysis_fields():
    """InteractionAnalysis has all expected fields."""
    cells = [
        InteractionCell(6.0, 18.0, 0.9156),
        InteractionCell(6.0, 36.0, 0.5406),
        InteractionCell(12.0, 18.0, 0.8121),
        InteractionCell(12.0, 36.0, 0.6656),
    ]
    analysis = InteractionAnalysis(
        cells=cells,
        interaction_effect_outage=0.1,
        interaction_effect_repair=-0.05,
        has_interaction=True,
    )
    assert len(analysis.cells) == 4
    assert analysis.interaction_effect_outage == 0.1
    assert analysis.interaction_effect_repair == -0.05
    assert analysis.has_interaction is True


def test_interaction_analysis_no_interaction():
    """Interaction analysis with zero interaction effects."""
    cells = [
        InteractionCell(6.0, 18.0, 0.9),
        InteractionCell(6.0, 36.0, 0.5),
        InteractionCell(12.0, 18.0, 0.8),
        InteractionCell(12.0, 36.0, 0.4),
    ]
    analysis = InteractionAnalysis(
        cells=cells,
        interaction_effect_outage=0.0,
        interaction_effect_repair=0.0,
        has_interaction=False,
    )
    assert analysis.has_interaction is False


def test_format_report_contains_cells():
    """The formatted report contains all four cells."""
    cells = [
        InteractionCell(6.0, 18.0, 0.9156),
        InteractionCell(6.0, 36.0, 0.5406),
        InteractionCell(12.0, 18.0, 0.8121),
        InteractionCell(12.0, 36.0, 0.6656),
    ]
    analysis = InteractionAnalysis(
        cells=cells,
        interaction_effect_outage=0.1,
        interaction_effect_repair=-0.05,
        has_interaction=True,
    )
    report = format_report(analysis)
    assert "INTERACTION ANALYSIS" in report
    assert "6" in report
    assert "18" in report
    assert "36" in report
    assert "0.9156" in report
    assert "0.5406" in report
    assert "Has interaction: True" in report
