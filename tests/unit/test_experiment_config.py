"""Unit tests for experiments/power_water/config.py.

These tests pin the water-side configuration surface introduced for the
Phase 3 sensitivity work. They verify default preservation (the documented
baseline experiment must not change) and validation of the pressure-driven
demand (PDD) thresholds that are now configurable.
"""

from __future__ import annotations

import pytest

from inframesh.experiments.power_water.config import ExperimentConfig


def test_defaults_preserve_documented_baseline():
    """Defaults must reproduce the documented baseline experiment exactly."""
    config = ExperimentConfig()

    assert config.horizon_seconds == 48 * 3600
    assert config.macro_step_seconds == 3600
    assert config.outage_time_seconds == 6 * 3600
    assert config.repair_time_seconds == 30 * 3600
    assert config.demand_model == "PDD"
    assert config.minimum_pressure_m == 0.0
    assert config.required_pressure_m == 20.0
    assert config.pressure_exponent == 0.5


def test_water_thresholds_are_configurable():
    """PDD thresholds accept alternative values within their valid domain."""
    config = ExperimentConfig(
        demand_model="DDA",
        minimum_pressure_m=2.0,
        required_pressure_m=25.0,
        pressure_exponent=0.75,
    )

    assert config.demand_model == "DDA"
    assert config.minimum_pressure_m == 2.0
    assert config.required_pressure_m == 25.0
    assert config.pressure_exponent == 0.75


@pytest.mark.parametrize("demand_model", ["PDD", "DDA"])
def test_supported_demand_models_accepted(demand_model: str):
    assert ExperimentConfig(demand_model=demand_model).demand_model == demand_model


def test_unknown_demand_model_rejected():
    with pytest.raises(ValueError, match="demand_model must be 'PDD' or 'DDA'"):
        ExperimentConfig(demand_model="DDD")


def test_negative_minimum_pressure_rejected():
    with pytest.raises(ValueError, match="minimum_pressure_m must be >= 0"):
        ExperimentConfig(minimum_pressure_m=-1.0)


def test_required_pressure_must_exceed_minimum():
    with pytest.raises(
        ValueError,
        match="required_pressure_m must be greater than minimum_pressure_m",
    ):
        ExperimentConfig(minimum_pressure_m=10.0, required_pressure_m=10.0)


def test_required_pressure_below_minimum_rejected():
    with pytest.raises(
        ValueError,
        match="required_pressure_m must be greater than minimum_pressure_m",
    ):
        ExperimentConfig(minimum_pressure_m=15.0, required_pressure_m=5.0)


def test_non_positive_pressure_exponent_rejected():
    with pytest.raises(ValueError, match="pressure_exponent must be > 0"):
        ExperimentConfig(pressure_exponent=0.0)


def test_config_is_frozen():
    """Water thresholds cannot be mutated after validation."""
    config = ExperimentConfig()
    with pytest.raises(Exception):
        config.required_pressure_m = 30.0  # type: ignore[misc]
