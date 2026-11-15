"""Unit tests for the KY4 outage-sweep orchestration.

The sweep itself solves WNTR networks and is not run in the test suite.
These tests cover the pure orchestration logic that decides what a run
may report: stopping at the first incomplete step, preserving the last
valid timestep, never inventing service for the unobserved remainder,
and summarising a transition only from executed durations.
"""

from __future__ import annotations

from types import SimpleNamespace

from inframesh.adapters.base import AdapterValidationError
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_runner import (
    _build_run_failure,
)
from ops import run_ky4_outage_sweep as sweep

ZERO_ROW_MESSAGE = (
    "WNTR returned no hydraulic results at t=7200 (error_code=0, "
    "status=error)"
)


def _config(**overrides) -> ExperimentConfig:
    """Return a valid experiment configuration for the sweep tests."""
    values = {
        "horizon_seconds": 48 * 3600,
        "macro_step_seconds": 3600,
        "outage_time_seconds": 6 * 3600,
        "repair_time_seconds": 12 * 3600,
    }
    values.update(overrides)
    return ExperimentConfig(**values)


def _fake_run(duration: int, status: str) -> dict:
    return {"outage_duration_hours": duration, "status": status, "steps": []}


# ---------------------------------------------------------------------------
# Transition summary
# ---------------------------------------------------------------------------


def test_summary_reports_transition_only_from_executed_durations():
    """A mixed outcome reports the observed interval, not a threshold."""
    summary = sweep._summarize_sweep(
        [
            _fake_run(6, "completed"),
            _fake_run(9, "completed"),
            _fake_run(15, "failed"),
            _fake_run(24, "failed"),
        ]
    )
    assert summary["longest_feasible_outage_hours"] == 9
    assert summary["shortest_infeasible_outage_hours"] == 15
    assert summary["transition_interval_supported"] is True
    assert summary["durations_tested_hours"] == [6, 9, 15, 24]


def test_summary_does_not_claim_a_transition_when_all_runs_complete():
    """All-feasible runs support no infeasible bound."""
    summary = sweep._summarize_sweep(
        [_fake_run(6, "completed"), _fake_run(24, "completed")]
    )
    assert summary["shortest_infeasible_outage_hours"] is None
    assert summary["transition_interval_supported"] is False


def test_summary_does_not_claim_a_transition_when_no_run_completes():
    """No feasible bound means no interval can be bounded."""
    summary = sweep._summarize_sweep(
        [_fake_run(6, "failed"), _fake_run(9, "failed")]
    )
    assert summary["longest_feasible_outage_hours"] is None
    assert summary["transition_interval_supported"] is False


def test_nan_become_none_for_json_artifacts():
    """Missing measurements must stay missing, not become numeric values."""
    assert sweep._float_or_none(float("nan")) is None
    assert sweep._float_or_none(None) is None
    assert sweep._float_or_none("not-a-number") is None
    assert sweep._float_or_none(3) == 3.0


def test_control_setup_gets_a_distinct_experiment_id():
    """A control sweep must not reuse the KY4 experiment ID."""
    assert sweep._experiment_id_for("ieee30-ky4") == sweep.EXPERIMENT_ID
    assert (
        sweep._experiment_id_for("ieee30-net3") == "net3-outage-sweep-48h"
    )
    assert sweep._experiment_id_for("ieee30-net3") != sweep._experiment_id_for(
        "ieee30-ky4"
    )


# ---------------------------------------------------------------------------
# Run orchestration
# ---------------------------------------------------------------------------


class _FakeAdapter:
    """Adapter stub recording events and optionally failing on one step."""

    def __init__(self, fail_at: float | None = None) -> None:
        self.config = SimpleNamespace(required_pressure_m=20.0)
        self.last_solver_warnings: tuple[str, ...] = ()
        self.events: list[tuple[str, str]] = []
        self.fail_at = fail_at

    def handle_event(self, event) -> None:
        self.events.append(
            (event.event_type.value, str(event.parameters["element_key"]))
        )

    def step(self, simulation_time: float, macro_step_seconds: int) -> None:
        if self.fail_at is not None and simulation_time == self.fail_at:
            raise AdapterValidationError(ZERO_ROW_MESSAGE)


class _FakeSetup:
    def __init__(self, fail_at: float | None = None) -> None:
        self.fail_at = fail_at
        self.built: list[_FakeAdapter] = []

    def build_water(self, config):
        adapter = _FakeAdapter(fail_at=self.fail_at)
        self.built.append(adapter)
        return adapter


def _record(adapter, t, step, pump) -> dict:
    return {
        "simulation_time_seconds": float(t),
        "simulation_time_hours": float(t) / 3600.0,
        "service_availability": 1.0,
        "min_junction_pressure_m": 20.0,
        "tank_levels_solved_m": {},
    }


def test_run_one_stops_at_first_failed_step(monkeypatch):
    """A failed step ends the run; later steps are not simulated."""
    monkeypatch.setattr(sweep, "_step_record", _record)
    config = _config()

    result = sweep._run_one(_FakeSetup(fail_at=7200.0), config, 6, "~@Pump-2")

    assert result["status"] == "failed"
    assert result["steps_solved"] == 2
    assert result["last_valid_seconds"] == 7200.0
    assert result["failure"]["failed_at_seconds"] == 7200.0
    assert result["failure"]["last_valid_seconds"] == 7200.0
    assert result["failure"]["category"] == "solver_non_convergence"
    assert result["unobserved_seconds"] == 48 * 3600 - 7200
    assert result["config"]["repair_time_seconds"] == 12 * 3600


def test_run_one_schedules_outage_and_repair_from_the_duration(monkeypatch):
    """The pump closes at the outage start and reopens at start + duration."""
    monkeypatch.setattr(sweep, "_step_record", _record)
    setup = _FakeSetup(fail_at=None)
    config = _config(horizon_seconds=14 * 3600)

    result = sweep._run_one(setup, config, 6, "~@Pump-2")

    assert result["status"] == "completed"
    assert setup.built[0].events == [
        ("water_disruption", "~@Pump-2"),
        ("repair_complete", "~@Pump-2"),
    ]


def test_run_one_records_failure_without_inventing_post_failure_service(
    monkeypatch,
):
    """No service value is produced for steps after the failure."""
    monkeypatch.setattr(
        sweep,
        "_step_record",
        lambda adapter, t, step, pump: {
            "simulation_time_seconds": float(t),
            "simulation_time_hours": float(t) / 3600.0,
            "service_availability": 0.5,
            "min_junction_pressure_m": 10.0,
            "tank_levels_solved_m": {},
        },
    )
    result = sweep._run_one(
        _FakeSetup(fail_at=7200.0),
        _config(horizon_seconds=14 * 3600),
        6,
        "~@Pump-2",
    )
    assert result["status"] == "failed"
    assert result["steps_solved"] == 2
    assert result["final_service"] == 0.5
    assert result["service_after_repair"] == []


# ---------------------------------------------------------------------------
# Coupled case failure record
# ---------------------------------------------------------------------------


def test_coupled_case_records_structured_failure(monkeypatch):
    """A coupled failure is recorded with its category and partial evidence."""

    class _CoordinatorState:
        simulation_time = 10800.0
        events_processed = 4
        service_history = [
            SimpleNamespace(
                simulation_time=3600.0,
                services={"power": 1.0, "water": 1.0},
            )
        ]

        def manifest(self):
            return None

    def _raise(*args, **kwargs):
        raise _build_run_failure(
            _config(),
            "coupled",
            _CoordinatorState(),
            AdapterValidationError(ZERO_ROW_MESSAGE),
        )

    monkeypatch.setattr(sweep, "run_coupled_scenario", _raise)
    config = _config()
    record = sweep._coupled_case(object(), config, 24, "~@Pump-2")
    assert record["status"] == "failed"
    assert record["failure_category"] == "solver_non_convergence"
    assert record["failure"]["last_valid_seconds"] == 3600.0
    assert record["metrics"] is None


# ---------------------------------------------------------------------------
# Direct-vs-coordinator equivalence
# ---------------------------------------------------------------------------


def _coordinated_completion(availabilities: list[float], minimum: float):
    """Return a coordinated-result stub with a water curve and metrics."""

    class _Result:
        water_curve = SimpleNamespace(
            points=[
                SimpleNamespace(availability=value)
                for value in availabilities
            ]
        )
        water = SimpleNamespace(min_availability=minimum)

    return _Result()


def test_equivalence_reports_compared_when_both_paths_complete(monkeypatch):
    """A completed direct run compared with a completed coordinator run."""
    monkeypatch.setattr(sweep, "_step_record", _record)
    monkeypatch.setattr(
        sweep,
        "run_coupled_scenario",
        lambda *args, **kwargs: _coordinated_completion(
            [1.0, 1.0, 0.5], 0.5
        ),
    )
    config = _config(horizon_seconds=14 * 3600)
    direct = sweep._run_one(
        _FakeSetup(fail_at=None), config, 6, "~@Pump-2"
    )

    record = sweep._equivalence_check(
        object(), config, 6, "~@Pump-2", reference_run=direct
    )

    assert record["status"] == "compared"
    assert record["direct_status"] == "completed"
    assert record["coordinated_samples"] == 2
    # The coordinator sample sequence is shorter than the direct one, so
    # the delta covers only the overlapping steps.
    assert record["max_abs_service_delta"] == 0.5
    assert record["direct_failure"] is None


def test_equivalence_reports_same_step_when_both_paths_fail(monkeypatch):
    """Agreement is claimed only when both paths stop at the same step."""
    monkeypatch.setattr(sweep, "_step_record", _record)

    class _CoordinatorState:
        simulation_time = 7200.0
        events_processed = 2
        service_history = [
            SimpleNamespace(
                simulation_time=3600.0,
                services={"power": 1.0, "water": 1.0},
            )
        ]

        def manifest(self):
            return None

    def _raise(*args, **kwargs):
        raise _build_run_failure(
            _config(),
            "coupled",
            _CoordinatorState(),
            AdapterValidationError(ZERO_ROW_MESSAGE),
        )

    monkeypatch.setattr(sweep, "run_coupled_scenario", _raise)
    config = _config()
    direct = sweep._run_one(
        _FakeSetup(fail_at=7200.0), config, 6, "~@Pump-2"
    )

    record = sweep._equivalence_check(
        object(), config, 6, "~@Pump-2", reference_run=direct
    )

    assert record["status"] == "both_failed"
    assert record["same_failure_step"] is True
    assert record["same_failure_category"] is True
    assert record["direct_failure"]["failed_at_seconds"] == 7200.0
    assert record["coordinator_failure"]["failed_at_seconds"] == 7200.0


def test_equivalence_does_not_claim_agreement_when_stop_steps_differ(
    monkeypatch,
):
    """Different stop steps are a discrepancy, not agreement."""
    monkeypatch.setattr(sweep, "_step_record", _record)

    class _CoordinatorState:
        simulation_time = 10800.0
        events_processed = 3
        service_history = [
            SimpleNamespace(
                simulation_time=3600.0,
                services={"power": 1.0, "water": 1.0},
            )
        ]

        def manifest(self):
            return None

    def _raise(*args, **kwargs):
        raise _build_run_failure(
            _config(),
            "coupled",
            _CoordinatorState(),
            AdapterValidationError(ZERO_ROW_MESSAGE),
        )

    monkeypatch.setattr(sweep, "run_coupled_scenario", _raise)
    config = _config()
    direct = sweep._run_one(
        _FakeSetup(fail_at=7200.0), config, 6, "~@Pump-2"
    )

    record = sweep._equivalence_check(
        object(), config, 6, "~@Pump-2", reference_run=direct
    )

    assert record["status"] == "coordinator_failed"
    assert record["same_failure_step"] is False
