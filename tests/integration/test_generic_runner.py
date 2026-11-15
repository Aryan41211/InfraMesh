"""Solver-backed integration tests for experiments/power_water/generic_runner.py.

These tests run the actual power->water cascade experiment on each
registered benchmark setup using pandapower and WNTR. They verify that
the generic framework works across different network topologies.

Skipped when pandapower or WNTR is not installed.
"""

from __future__ import annotations

import pytest

try:  # optional solver dependencies
    import pandapower as pp  # noqa: F401
    import wntr  # noqa: F401
    SOLVERS_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only without solvers
    SOLVERS_AVAILABLE = False

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import (
    BENCHMARK_SETUPS,
    get_benchmark_setup,
    list_benchmark_setups,
)
from inframesh.experiments.power_water.generic_runner import run_experiment


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_ieee30_net3_reproduces_baseline_resilience():
    """IEEE 30-bus + WNTR Net3 reproduces the documented baseline (0.6656)."""
    setup = get_benchmark_setup("ieee30-net3")
    config = ExperimentConfig(
        horizon_seconds=48 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=6 * 3600,
        repair_time_seconds=30 * 3600,
        seed=42,
    )
    result = run_experiment(setup, config)

    assert result.isolated.water.resilience_score == pytest.approx(1.0)
    assert result.coupled.water.resilience_score == pytest.approx(
        0.6656, abs=1e-4
    )
    assert result.water_resilience_loss == pytest.approx(0.3344, abs=1e-4)
    assert result.coupled.power.mean_availability == pytest.approx(
        0.9833, abs=1e-4
    )


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_ieee14_net3_no_cascade_meshed_topology():
    """IEEE 14-bus + WNTR Net3 shows no cascade (meshed network)."""
    setup = get_benchmark_setup("ieee14-net3")
    config = ExperimentConfig(
        horizon_seconds=48 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=6 * 3600,
        repair_time_seconds=30 * 3600,
        seed=42,
    )
    result = run_experiment(setup, config)

    assert result.isolated.water.resilience_score == pytest.approx(1.0)
    assert result.coupled.water.resilience_score == pytest.approx(1.0)
    assert result.water_resilience_loss == pytest.approx(0.0)
    assert result.water_additional_deficit == pytest.approx(0.0)


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_ieee118_net3_cascade_similar_to_ieee30():
    """IEEE 118-bus + WNTR Net3 shows cascade similar to IEEE 30-bus."""
    setup = get_benchmark_setup("ieee118-net3")
    config = ExperimentConfig(
        horizon_seconds=48 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=6 * 3600,
        repair_time_seconds=30 * 3600,
        seed=42,
    )
    result = run_experiment(setup, config)

    assert result.isolated.water.resilience_score == pytest.approx(1.0)
    assert result.coupled.water.resilience_score == pytest.approx(
        0.6656, abs=1e-4
    )
    assert result.water_resilience_loss == pytest.approx(0.3344, abs=1e-4)


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_isolated_mode_water_unaffected_all_benchmarks():
    """In isolated mode, water service is 1.0 for all benchmarks."""
    config = ExperimentConfig(
        horizon_seconds=12 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=3 * 3600,
        repair_time_seconds=9 * 3600,
        seed=7,
    )
    for setup_id in list_benchmark_setups():
        if setup_id == "ieee30-net1":
            continue  # structural validation only, no pump
        setup = get_benchmark_setup(setup_id)
        result = run_experiment(setup, config)
        assert result.isolated.water.resilience_score == pytest.approx(
            1.0
        ), f"{setup_id}: isolated water should be 1.0"


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_ieee30_net1_raises_value_error_no_pump():
    """IEEE 30-bus + WNTR Net1 raises ValueError (no pump labelled 'nonexistent')."""
    setup = get_benchmark_setup("ieee30-net1")
    config = ExperimentConfig()
    with pytest.raises(ValueError, match="Expected exactly one pump"):
        run_experiment(setup, config)


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_all_registered_setups_have_results():
    """Every registered setup (except structural-only) produces a result."""
    config = ExperimentConfig(
        horizon_seconds=8 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=2 * 3600,
        repair_time_seconds=6 * 3600,
        seed=7,
    )
    for setup_id in list_benchmark_setups():
        if setup_id == "ieee30-net1":
            continue  # structural validation only
        setup = get_benchmark_setup(setup_id)
        result = run_experiment(setup, config)
        assert result.setup is setup
        assert result.isolated.mode == "isolated"
        assert result.coupled.mode == "coupled"
        assert result.cascade_summary
