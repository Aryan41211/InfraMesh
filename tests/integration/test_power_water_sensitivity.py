"""Fast unit tests for experiments/power_water/sensitivity.py.

These tests do not run the full solver-backed experiment. They verify
the structure, ranking logic, and parameter specification of the
sensitivity analysis module.
"""

from __future__ import annotations

from inframesh.experiments.power_water.sensitivity import (
    ExperimentSensitivityAnalysis,
    ExperimentSensitivityResult,
    PARAMETER_SPECS,
)


# ---------------------------------------------------------------------------
# Parameter specification tests
# ---------------------------------------------------------------------------


def test_parameter_specs_have_required_fields():
    """Every parameter spec has a config field, unit, baseline, and provenance."""
    for name, spec in PARAMETER_SPECS.items():
        assert spec.config_field
        assert spec.unit
        assert spec.test_values
        assert spec.meaning
        assert spec.provenance
        assert spec.permitted_min < spec.permitted_max


def test_parameter_specs_baselines_match_config_defaults():
    """Parameter spec baselines match ExperimentConfig defaults."""
    from inframesh.experiments.power_water.config import ExperimentConfig

    cfg = ExperimentConfig()
    assert PARAMETER_SPECS["pump_efficiency"].baseline == cfg.pump_efficiency
    assert PARAMETER_SPECS["motor_efficiency"].baseline == cfg.motor_efficiency
    assert PARAMETER_SPECS["power_factor"].baseline == cfg.power_factor


def test_parameter_specs_provenance_documented():
    """Every parameter spec documents its provenance."""
    for name, spec in PARAMETER_SPECS.items():
        assert spec.provenance in (
            "scenario assumption",
            "assumed",
            "assumed (Net3 [ENERGY] Global Efficiency = 75)",
        )


# ---------------------------------------------------------------------------
# Ranking logic tests (no experiment execution)
# ---------------------------------------------------------------------------


def test_rank_by_absolute_sensitivity():
    """Ranking by absolute sensitivity returns results in descending order."""
    results = [
        ExperimentSensitivityResult(
            parameter_name="a",
            config_field="a",
            unit="unit",
            baseline_value=1.0,
            test_value=2.0,
            provenance="assumed",
            meaning="param a",
            base_water_resilience=0.5,
            test_water_resilience=0.7,
            base_mean_water_service=0.5,
            test_mean_water_service=0.7,
            sensitivity=0.2,
            normalized_sensitivity=0.4,
        ),
        ExperimentSensitivityResult(
            parameter_name="b",
            config_field="b",
            unit="unit",
            baseline_value=1.0,
            test_value=2.0,
            provenance="assumed",
            meaning="param b",
            base_water_resilience=0.5,
            test_water_resilience=0.9,
            base_mean_water_service=0.5,
            test_mean_water_service=0.9,
            sensitivity=0.4,
            normalized_sensitivity=0.8,
        ),
        ExperimentSensitivityResult(
            parameter_name="c",
            config_field="c",
            unit="unit",
            baseline_value=1.0,
            test_value=2.0,
            provenance="assumed",
            meaning="param c",
            base_water_resilience=0.5,
            test_water_resilience=0.55,
            base_mean_water_service=0.5,
            test_mean_water_service=0.55,
            sensitivity=0.05,
            normalized_sensitivity=0.1,
        ),
    ]
    analysis = ExperimentSensitivityAnalysis(
        horizon_seconds=48 * 3600,
        baseline_config=None,  # type: ignore[arg-type]
        results=results,
    )
    ranked = analysis.rank_by_absolute_sensitivity()
    assert [r.parameter_name for r in ranked] == ["b", "a", "c"]


def test_rank_by_normalized_sensitivity_puts_none_last():
    """Ranking by normalized sensitivity puts None values last."""
    results = [
        ExperimentSensitivityResult(
            parameter_name="a",
            config_field="a",
            unit="unit",
            baseline_value=1.0,
            test_value=2.0,
            provenance="assumed",
            meaning="param a",
            base_water_resilience=0.5,
            test_water_resilience=0.7,
            base_mean_water_service=0.5,
            test_mean_water_service=0.7,
            sensitivity=0.2,
            normalized_sensitivity=0.4,
        ),
        ExperimentSensitivityResult(
            parameter_name="b",
            config_field="b",
            unit="unit",
            baseline_value=0.0,
            test_value=1.0,
            provenance="assumed",
            meaning="param b",
            base_water_resilience=0.5,
            test_water_resilience=0.9,
            base_mean_water_service=0.5,
            test_mean_water_service=0.9,
            sensitivity=0.4,
            normalized_sensitivity=None,
        ),
    ]
    analysis = ExperimentSensitivityAnalysis(
        horizon_seconds=48 * 3600,
        baseline_config=None,  # type: ignore[arg-type]
        results=results,
    )
    ranked = analysis.rank_by_normalized_sensitivity()
    assert [r.parameter_name for r in ranked] == ["a", "b"]


def test_sensitivity_result_fields():
    """ExperimentSensitivityResult has all expected fields."""
    result = ExperimentSensitivityResult(
        parameter_name="pump_efficiency",
        config_field="pump_efficiency",
        unit="dimensionless (fraction)",
        baseline_value=0.75,
        test_value=0.65,
        provenance="assumed",
        meaning="Pump hydraulic efficiency.",
        base_water_resilience=0.6656,
        test_water_resilience=0.7000,
        base_mean_water_service=0.6656,
        test_mean_water_service=0.7000,
        sensitivity=-0.672,
        normalized_sensitivity=-0.101,
    )
    assert result.parameter_name == "pump_efficiency"
    assert result.config_field == "pump_efficiency"
    assert result.baseline_value == 0.75
    assert result.test_value == 0.65
