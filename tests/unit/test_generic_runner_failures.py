"""Unit tests for structured experiment-run failures.

These tests do not solve power or water networks. They verify that a
failed run keeps its evidence separate from a successful run:

* the failure category is derived conservatively from the exception
  chain and never turns a software defect into a hydraulic finding;
* partial metrics cover only the observed interval and never extend the
  last observed value across the unobserved remainder of the horizon;
* the failing macro step, the last valid sample, and the observed
  interval are recorded explicitly;
* a coordinator failure is converted into ``ExperimentRunFailure``
  carrying the last valid timestep from the live coordinator state.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from inframesh.adapters.base import AdapterValidationError
from inframesh.adapters.power.power_adapter import PowerSolverError
from inframesh.experiments.power_water import generic_runner
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_runner import (
    ExperimentRunFailure,
    FailureCategory,
    _build_run_failure,
    _partial_metrics,
    classify_run_failure,
)

ZERO_ROW_MESSAGE = (
    "WNTR returned no hydraulic results at t=7200 (error_code=0, "
    "status=error); solver warnings: Simulation did not converge at "
    "time 7200.0. Maximum iterations reached"
)


def _point(simulation_time: float, power: float, water: float):
    return SimpleNamespace(
        simulation_time=simulation_time,
        services={"power": power, "water": water},
    )


class _FakeCoordinatorState:
    """Minimal coordinator state for building a failure record."""

    def __init__(self, history, simulation_time: float) -> None:
        self.service_history = history
        self.simulation_time = simulation_time
        self.events_processed = 19

    def manifest(self):
        return None


# ---------------------------------------------------------------------------
# Failure classification
# ---------------------------------------------------------------------------


def test_zero_row_result_is_solver_non_convergence():
    """A zero-row WNTR diagnostic classifies as solver non-convergence."""
    error = AdapterValidationError(ZERO_ROW_MESSAGE)
    assert (
        classify_run_failure(error)
        is FailureCategory.SOLVER_NON_CONVERGENCE
    )


def test_typed_power_non_convergence_is_solver_failure():
    """A typed power non-convergence is not reported as invalid input."""
    error = PowerSolverError(
        "non_convergence",
        "power flow result not verified at t=0: non_convergence",
    )
    assert (
        classify_run_failure(error)
        is FailureCategory.SOLVER_NON_CONVERGENCE
    )


def test_typed_invalid_power_result_remains_invalid_input():
    """A malformed power result is not silently called non-convergence."""
    error = PowerSolverError(
        "invalid_result", "power flow result not verified: non_finite_bus_voltage"
    )
    assert classify_run_failure(error) is FailureCategory.INVALID_INPUT


def test_value_error_is_invalid_configuration():
    """Configuration validation errors are not solver failures."""
    assert (
        classify_run_failure(ValueError("unknown benchmark setup"))
        is FailureCategory.INVALID_CONFIGURATION
    )


def test_unexpected_exception_is_not_a_hydraulic_finding():
    """An unrelated software error must never be reported as hydraulics."""
    assert (
        classify_run_failure(KeyError("pump ~@Pump-1"))
        is FailureCategory.UNEXPECTED_SOFTWARE_ERROR
    )


def test_classification_follows_the_exception_chain():
    """A non-convergence wrapped by the coordinator is still detected."""
    cause = AdapterValidationError(ZERO_ROW_MESSAGE)
    wrapper = RuntimeError("water adapter step failed at t=7200")
    wrapper.__cause__ = cause
    classified = classify_run_failure(wrapper)
    assert classified is FailureCategory.SOLVER_NON_CONVERGENCE


# ---------------------------------------------------------------------------
# Partial metrics
# ---------------------------------------------------------------------------


def test_partial_metrics_are_none_without_history():
    """No service samples means no metrics, not zero-service metrics."""
    partial, error = _partial_metrics([], 48 * 3600)
    assert partial is None
    assert error is None


def test_partial_metrics_do_not_extend_across_the_unobserved_horizon():
    """Partial deficit integrates only the observed interval.

    Last observed availability is 0.5 at t=7200. If the unobserved
    remainder were included by extending that value, the cumulative
    deficit would be ~83700 service-seconds; the observed-interval
    integral is 900 service-seconds.
    """
    history = [
        _point(3600.0, power=1.0, water=1.0),
        _point(7200.0, power=1.0, water=0.5),
    ]
    partial, error = _partial_metrics(history, 48 * 3600)
    assert error is None
    assert partial is not None
    assert partial.observed_interval_seconds == 7200.0
    assert partial.intended_horizon_seconds == 48 * 3600
    assert partial.last_valid_seconds == 7200.0
    assert partial.water is not None
    assert partial.water.cumulative_deficit == pytest.approx(900.0)
    assert partial.water.mean_availability == pytest.approx(0.75)


def test_failure_record_separates_observed_and_unobserved_intervals():
    """The failure record keeps the valid interval and the remainder apart."""
    history = [
        _point(3600.0, power=1.0, water=1.0),
        _point(7200.0, power=1.0, water=0.5),
    ]
    coord = _FakeCoordinatorState(history, simulation_time=10800.0)
    config = ExperimentConfig(horizon_seconds=48 * 3600)
    error = AdapterValidationError(ZERO_ROW_MESSAGE)
    error.__cause__ = None

    failure = _build_run_failure(config, "coupled", coord, error).failure

    assert failure.category is FailureCategory.SOLVER_NON_CONVERGENCE
    assert failure.failed_at_seconds == 10800.0
    assert failure.last_valid_seconds == 7200.0
    assert failure.observed_interval_seconds == 7200.0
    assert failure.intended_horizon_seconds == 48 * 3600
    assert failure.unobserved_seconds == 48 * 3600 - 7200
    assert failure.events_processed == 19
    assert failure.partial is not None
    assert failure.partial.observed_interval_seconds == 7200.0
    # The record stays serialisable for the experiment artifact.
    encoded = json.loads(json.dumps(failure.to_dict()))
    assert encoded["category"] == "solver_non_convergence"
    assert encoded["partial"]["water"]["cumulative_deficit"] == 900.0


def test_failure_before_any_sample_records_no_partial_metrics():
    """A failure at the first step must not invent partial metrics."""
    coord = _FakeCoordinatorState([], simulation_time=0.0)
    config = ExperimentConfig(horizon_seconds=48 * 3600)
    failure = _build_run_failure(
        config, "isolated", coord, AdapterValidationError(ZERO_ROW_MESSAGE)
    ).failure
    assert failure.last_valid_seconds is None
    assert failure.observed_interval_seconds == 0.0
    assert failure.unobserved_seconds == 48 * 3600
    assert failure.partial is None


# ---------------------------------------------------------------------------
# Runner integration
# ---------------------------------------------------------------------------


class _FakeSetup:
    """Setup stub exposing only what ``_run_mode`` needs."""

    line_index = 0
    pump_mappings = ()

    def build_power(self, config):
        return None, object()

    def build_water(self, config):
        return object()


class _FailingCoordinator:
    """Coordinator stub that fails on the third macro step."""

    def __init__(self, config) -> None:
        self.config = config
        self.simulation_time = 0.0
        self.events_processed = 0
        self.service_history = []

    def register_adapter(self, name, adapter) -> None:
        return None

    def register_pump_coupling(self, coupling) -> None:
        return None

    def schedule_event(self, *args, **kwargs) -> None:
        return None

    def run(self, scenario_hash: str = "synthetic"):
        self.service_history = [
            _point(3600.0, power=1.0, water=1.0),
            _point(7200.0, power=1.0, water=0.8),
        ]
        self.simulation_time = 10800.0
        self.events_processed = 3
        cause = AdapterValidationError(ZERO_ROW_MESSAGE)
        raise RuntimeError(
            "water adapter step failed at t=10800: no hydraulic results"
        ) from cause

    def manifest(self):
        return None


def test_run_mode_converts_coordinator_failure(monkeypatch):
    """A failing coordinator run becomes a structured ``ExperimentRunFailure``."""
    monkeypatch.setattr(
        generic_runner, "SimulationCoordinator", _FailingCoordinator
    )
    config = ExperimentConfig(horizon_seconds=48 * 3600)

    with pytest.raises(ExperimentRunFailure) as excinfo:
        generic_runner._run_mode(
            config, _FakeSetup(), "isolated", line_outage=False
        )

    failure = excinfo.value.failure
    assert failure.mode == "isolated"
    assert failure.category is FailureCategory.SOLVER_NON_CONVERGENCE
    assert failure.failed_at_seconds == 10800.0
    assert failure.last_valid_seconds == 7200.0
    assert failure.partial is not None
    assert failure.partial.water is not None
    assert failure.partial.water.mean_availability == pytest.approx(0.9)
    assert any(
        "AdapterValidationError" in item for item in failure.cause_chain
    )
