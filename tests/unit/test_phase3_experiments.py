"""Unit tests for the Phase 3 experiment orchestration.

The solvers are not run here. These tests cover the design definitions,
the OAT effect arithmetic, failure accounting, and the matched
cross-configuration comparison, including its refusal to compare
artifacts that do not share a common random-number seed.
"""

from __future__ import annotations

import json

import pytest

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_runner import FailureCategory
from inframesh.experiments.power_water.robustness import (
    ParameterDomain,
    TrialOutcome,
    STATUS_FAILED,
    STATUS_INFEASIBLE,
    STATUS_SUCCESS,
    apply_variation,
)
from ops import run_phase3_experiments as phase3


def _outcome(
    trial_id: str,
    status: str,
    varied: dict | None = None,
    metrics: dict | None = None,
    category: str | None = None,
    failed_at: float | None = None,
) -> TrialOutcome:
    return TrialOutcome(
        experiment_id=f"exp-{trial_id}",
        trial_id=trial_id,
        setup_id="ieee30-net3",
        design="oat",
        seed=42,
        varied=varied or {},
        config={},
        status=status,
        category=category,
        failed_at_seconds=failed_at,
        last_valid_seconds=None,
        observed_interval_seconds=0.0,
        intended_horizon_seconds=48 * 3600.0,
        events_processed=None,
        metrics=metrics,
    )


# ---------------------------------------------------------------------------
# Design definitions
# ---------------------------------------------------------------------------


def test_oat_domains_have_baselines_and_supported_names():
    for setup_id in ("ieee30-net3", "ieee30-ky4"):
        for domain in phase3.oat_domains(setup_id):
            assert domain.baseline in domain.values
            assert domain.name in {
                "outage_start_hours",
                "outage_duration_hours",
                "required_pressure_m",
                "minimum_pressure_m",
                "pressure_exponent",
                "demand_model",
                "macro_step_seconds",
            }


def test_oat_excludes_parameters_that_cancel_out():
    names = {domain.name for domain in phase3.oat_domains("ieee30-net3")}
    assert "pump_efficiency" not in names
    assert "motor_efficiency" not in names
    assert "power_factor" not in names


def test_ky4_oat_uses_denser_duration_grid():
    ky4 = {
        domain.name: domain for domain in phase3.oat_domains("ieee30-ky4")
    }
    net3 = {
        domain.name: domain
        for domain in phase3.oat_domains("ieee30-net3")
    }
    assert len(ky4["outage_duration_hours"].values) > len(
        net3["outage_duration_hours"].values
    )
    assert 12.0 in ky4["outage_duration_hours"].values


def test_mc_duration_upper_bound_is_configuration_specific():
    ky4 = {
        domain.name: domain for domain in phase3.mc_domains("ieee30-ky4")
    }
    net3 = {
        domain.name: domain
        for domain in phase3.mc_domains("ieee30-net3")
    }
    assert ky4["outage_duration_hours"].upper == 24.0
    assert net3["outage_duration_hours"].upper == 30.0


def test_mc_timing_domains_quantize_to_hours():
    for domain in phase3.mc_domains("ieee30-net3"):
        if domain.name in (
            "outage_start_hours",
            "outage_duration_hours",
        ):
            assert domain.quantize == 1.0


def test_bounded_domains_always_fit_inside_the_horizon():
    base = ExperimentConfig(
        horizon_seconds=int(phase3.BOUNDED_HORIZON_HOURS * 3600),
        outage_time_seconds=2 * 3600,
        repair_time_seconds=8 * 3600,
    )
    domains = phase3.bounded_domains()
    starts = next(d for d in domains if d.name == "outage_start_hours")
    durations = next(
        d for d in domains if d.name == "outage_duration_hours"
    )

    for start in starts.values:
        for duration in durations.values:
            config = apply_variation(
                base,
                {
                    "outage_start_hours": start,
                    "outage_duration_hours": duration,
                },
            )
            assert config.repair_time_seconds < config.horizon_seconds


def test_bounded_design_is_identical_for_every_setup():
    """A matched comparison must not give one setup a wider scenario space."""
    assert phase3.bounded_domains() == phase3.bounded_domains()


# ---------------------------------------------------------------------------
# OAT effects
# ---------------------------------------------------------------------------


def _domain() -> ParameterDomain:
    return ParameterDomain(
        name="required_pressure_m",
        unit="m",
        rationale="threshold",
        values=(20.0, 25.0),
        baseline=20.0,
    )


def test_effects_are_relative_to_the_baseline_trial():
    baseline = _outcome(
        "baseline",
        STATUS_SUCCESS,
        metrics={
            "water_mean_availability": 0.8,
            "water_resilience_score": 0.9,
        },
    )
    trial = _outcome(
        "trial",
        STATUS_SUCCESS,
        varied={"required_pressure_m": 25.0},
        metrics={
            "water_mean_availability": 0.7,
            "water_resilience_score": 0.8,
        },
    )

    effects = phase3._effects([baseline, trial], baseline, [_domain()])

    assert len(effects) == 1
    effect = effects[0]
    assert effect["parameter"] == "required_pressure_m"
    assert effect["deltas"]["water_mean_availability"] == pytest.approx(-0.1)
    normalized = effect["normalized_deltas"]["water_mean_availability"]
    assert normalized == pytest.approx(
        (-0.1 / 0.8) / (5.0 / 20.0)
    )


def test_effects_skip_failed_trials_and_baseline():
    baseline = _outcome(
        "baseline",
        STATUS_SUCCESS,
        metrics={"water_mean_availability": 0.8},
    )
    failed = _outcome(
        "failed",
        STATUS_FAILED,
        varied={"required_pressure_m": 30.0},
        category=FailureCategory.SOLVER_NON_CONVERGENCE.value,
    )

    assert phase3._effects([baseline, failed], baseline, [_domain()]) == []


def test_effects_skip_normalization_when_baseline_is_zero():
    domain = ParameterDomain(
        name="minimum_pressure_m",
        unit="m",
        rationale="zero-delivery pressure",
        values=(0.0, 2.5),
        baseline=0.0,
    )
    baseline = _outcome(
        "baseline",
        STATUS_SUCCESS,
        metrics={"water_mean_availability": 0.8},
    )
    trial = _outcome(
        "trial",
        STATUS_SUCCESS,
        varied={"minimum_pressure_m": 2.5},
        metrics={"water_mean_availability": 0.75},
    )

    effects = phase3._effects([baseline, trial], baseline, [domain])

    assert effects[0]["deltas"]["water_mean_availability"] == pytest.approx(
        -0.05
    )
    assert effects[0]["normalized_deltas"] == {}


def test_effects_empty_when_baseline_failed():
    baseline = _outcome("baseline", STATUS_FAILED)
    trial = _outcome(
        "trial",
        STATUS_SUCCESS,
        varied={"required_pressure_m": 25.0},
        metrics={"water_mean_availability": 0.8},
    )
    assert phase3._effects([baseline, trial], baseline, [_domain()]) == []


def test_failure_times_are_reported_in_hours():
    outcomes = [
        _outcome("ok", STATUS_SUCCESS),
        _outcome(
            "a", STATUS_FAILED, category="solver_non_convergence",
            failed_at=21 * 3600.0,
        ),
        _outcome(
            "b", STATUS_FAILED, category="solver_non_convergence",
            failed_at=10 * 3600.0,
        ),
        _outcome("c", STATUS_INFEASIBLE),
    ]

    summary = phase3._failure_times(outcomes)

    assert summary["failed_trials"] == 2
    assert summary["failed_at_hours"] == [10.0, 21.0]
    assert summary["earliest_failure_seconds"] == 10 * 3600.0
    assert summary["latest_failure_seconds"] == 21 * 3600.0


# ---------------------------------------------------------------------------
# Cross-configuration comparison
# ---------------------------------------------------------------------------


def _artifact(
    setup_id: str,
    outcomes: list[dict],
    seed: int = 7,
    design: str = "mc",
) -> dict:
    return {
        "design": design,
        "setup_id": setup_id,
        "master_seed": seed,
        "reference": {"status": "success"},
        "summary": {"successes": len(outcomes)},
        "outcomes": outcomes,
    }


def _mc_record(
    trial_id: str,
    status: str,
    mean: float | None = None,
    category: str | None = None,
) -> dict:
    return {
        "trial_id": trial_id,
        "status": status,
        "category": category,
        "failed_at_seconds": 12 * 3600.0 if status == "failed" else None,
        "varied": {"outage_duration_hours": 12.0},
        "metrics": (
            {"water_mean_availability": mean, "water_min_availability": mean}
            if status == "success"
            else None
        ),
    }


def _write(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_cross_reports_matched_counts_and_paired_deltas(tmp_path):
    left = _artifact(
        "ieee30-net3",
        [
            _mc_record("mc-t001", "success", 0.9),
            _mc_record("mc-t002", "success", 0.8),
            _mc_record("mc-t003", "failed", category="solver_non_convergence"),
            _mc_record("mc-t004", "failed", category="solver_non_convergence"),
        ],
    )
    right = _artifact(
        "ieee30-ky4",
        [
            _mc_record("mc-t001", "success", 0.7),
            _mc_record("mc-t002", "failed", category="solver_non_convergence"),
            _mc_record("mc-t003", "success", 0.6),
            _mc_record("mc-t004", "failed", category="solver_non_convergence"),
        ],
    )
    left_path = tmp_path / "left.json"
    right_path = tmp_path / "right.json"
    out_path = tmp_path / "cross.json"
    _write(left_path, left)
    _write(right_path, right)

    payload = phase3.run_cross(str(left_path), str(right_path), str(out_path))

    assert payload["counts"] == {
        "matched_trials": 4,
        "both_successful": 1,
        "left_success_right_failed": 1,
        "left_failed_right_success": 1,
        "both_failed": 1,
        "status_mismatch": 0,
        "missing_left": 0,
        "missing_right": 0,
    }
    assert payload["paired_deltas_right_minus_left"][
        "water_mean_availability"
    ]["n"] == 1
    assert payload["paired_deltas_right_minus_left"][
        "water_mean_availability"
    ]["mean"] == pytest.approx(-0.2)
    assert out_path.exists()


def test_cross_rejects_mismatched_master_seeds(tmp_path):
    left_path = tmp_path / "left.json"
    right_path = tmp_path / "right.json"
    _write(
        left_path,
        _artifact("ieee30-net3", [_mc_record("mc-t001", "success", 0.9)]),
    )
    _write(
        right_path,
        _artifact(
            "ieee30-ky4",
            [_mc_record("mc-t001", "success", 0.9)],
            seed=8,
        ),
    )

    with pytest.raises(ValueError, match="master seed"):
        phase3.run_cross(str(left_path), str(right_path), str(tmp_path / "o.json"))


def test_cross_rejects_non_repeated_trial_artifacts(tmp_path):
    left_path = tmp_path / "left.json"
    right_path = tmp_path / "right.json"
    left = _artifact("ieee30-net3", [])
    left["design"] = "oat"
    _write(left_path, left)
    _write(right_path, _artifact("ieee30-ky4", []))

    with pytest.raises(ValueError, match="mc or bounded artifacts"):
        phase3.run_cross(str(left_path), str(right_path), str(tmp_path / "o.json"))


def test_cross_rejects_mixed_designs(tmp_path):
    left_path = tmp_path / "left.json"
    right_path = tmp_path / "right.json"
    _write(
        left_path,
        _artifact(
            "ieee30-net3",
            [_mc_record("mc-t001", "success", 0.9)],
            design="mc",
        ),
    )
    _write(
        right_path,
        _artifact(
            "ieee30-ky4",
            [_mc_record("mc-t001", "success", 0.9)],
            design="bounded",
        ),
    )

    with pytest.raises(ValueError, match="matching designs"):
        phase3.run_cross(str(left_path), str(right_path), str(tmp_path / "o.json"))


def test_cross_accepts_matching_bounded_artifacts(tmp_path):
    left_path = tmp_path / "left.json"
    right_path = tmp_path / "right.json"
    _write(
        left_path,
        _artifact(
            "ieee30-net3",
            [_mc_record("bounded-t001", "success", 0.9)],
            design="bounded",
        ),
    )
    _write(
        right_path,
        _artifact(
            "ieee30-ky4",
            [_mc_record("bounded-t001", "success", 0.999)],
            design="bounded",
        ),
    )

    payload = phase3.run_cross(
        str(left_path), str(right_path), str(tmp_path / "o.json")
    )

    assert payload["counts"]["both_successful"] == 1
    assert payload["paired_deltas_right_minus_left"][
        "water_mean_availability"
    ]["mean"] == pytest.approx(0.099)
