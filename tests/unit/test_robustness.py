"""Unit tests for the Phase 3 robustness protocol (no solver required)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_runner import (
    DomainMetrics,
    ExperimentRunFailure,
    FailureCategory,
    ModeResult,
    RunFailure,
)
from inframesh.experiments.power_water.robustness import (
    InfeasibleSpec,
    ParameterDomain,
    STATUS_FAILED,
    STATUS_INFEASIBLE,
    STATUS_SUCCESS,
    TrialOutcome,
    TrialSpec,
    apply_variation,
    baseline_trial,
    describe,
    ensure_unique_experiment_ids,
    is_feasible,
    oat_trials,
    run_trial,
    sample_specs,
    service_restoration_delay,
    summarise,
)
from inframesh.metrics.service_curve import ServiceCurve, ServiceCurvePoint

HOUR = 3600.0


def _mode_result(
    mean: float,
    minimum: float,
    deficit: float,
    score: float,
    points: list[tuple[float, float]],
    t90: float | None = None,
) -> ModeResult:
    curve = ServiceCurve(
        service_id="water",
        points=[
            ServiceCurvePoint(simulation_time=time, availability=value)
            for time, value in points
        ],
    )
    domain = DomainMetrics(
        service_id="water",
        mean_availability=mean,
        min_availability=minimum,
        max_deficit=1.0 - minimum,
        average_deficit=1.0 - mean,
        cumulative_deficit=deficit,
        resilience_score=score,
        t90_seconds=t90,
        t90_recovered=t90 is not None,
    )
    return ModeResult(
        mode="coupled",
        power=domain,
        water=domain,
        power_curve=curve,
        water_curve=curve,
        events_processed=4,
        manifest_hash="test",
    )


def _failure(
    category: FailureCategory = FailureCategory.SOLVER_NON_CONVERGENCE,
    failed_at: float = 21 * HOUR,
    last_valid: float = 20 * HOUR,
) -> ExperimentRunFailure:
    return ExperimentRunFailure(
        RunFailure(
            mode="coupled",
            category=category,
            error_type="AdapterValidationError",
            message="WNTR did not complete the macro step",
            failed_at_seconds=failed_at,
            last_valid_seconds=last_valid,
            observed_interval_seconds=last_valid,
            unobserved_seconds=48 * HOUR - last_valid,
            intended_horizon_seconds=48 * HOUR,
            events_processed=3,
            cause_chain=("AdapterValidationError: boom",),
            partial=None,
        )
    )


def _spec(
    trial_id: str = "t1",
    varied: dict | None = None,
    config: ExperimentConfig | None = None,
) -> TrialSpec:
    config = config or ExperimentConfig()
    return TrialSpec(
        trial_id=trial_id,
        setup_id="ieee30-net3",
        design="test",
        seed=config.seed,
        varied=varied or {},
        config=config,
    )


def _outcome(
    trial_id: str,
    status: str,
    value: float | None = None,
    duration: float = 12.0,
) -> TrialOutcome:
    categories = {
        STATUS_SUCCESS: None,
        STATUS_FAILED: "solver_non_convergence",
        STATUS_INFEASIBLE: "invalid_configuration",
    }
    return TrialOutcome(
        experiment_id=f"id-{trial_id}",
        trial_id=trial_id,
        setup_id="ieee30-net3",
        design="test",
        seed=42,
        varied={"outage_duration_hours": duration},
        config={},
        status=status,
        category=categories[status],
        failed_at_seconds=None,
        last_valid_seconds=48 * HOUR if status == STATUS_SUCCESS else 20 * HOUR,
        observed_interval_seconds=48 * HOUR if status == STATUS_SUCCESS else 20 * HOUR,
        intended_horizon_seconds=48 * HOUR,
        events_processed=4,
        metrics=(
            {"water_mean_availability": value}
            if status == STATUS_SUCCESS
            else None
        ),
    )


# ---------------------------------------------------------------------------
# Parameter domains and configuration construction
# ---------------------------------------------------------------------------


def test_parameter_domain_requires_baseline_in_values():
    with pytest.raises(ValueError, match="baseline"):
        ParameterDomain(
            name="required_pressure_m",
            unit="m",
            rationale="threshold",
            values=(10.0, 20.0),
            baseline=15.0,
        )


def test_parameter_domain_rejects_unknown_parameter():
    with pytest.raises(ValueError, match="unsupported parameter"):
        ParameterDomain(
            name="made_up",
            unit="-",
            rationale="none",
            values=(1.0,),
            baseline=1.0,
        )


def test_parameter_domain_requires_bounds_for_distribution():
    with pytest.raises(ValueError, match="requires lower and upper"):
        ParameterDomain(
            name="pump_efficiency",
            unit="-",
            rationale="efficiency",
            values=(0.75,),
            baseline=0.75,
            distribution="uniform",
        )


def test_parameter_domain_requires_positive_log_bounds():
    with pytest.raises(ValueError, match="positive lower bound"):
        ParameterDomain(
            name="pressure_exponent",
            unit="-",
            rationale="exponent",
            values=(0.5,),
            baseline=0.5,
            distribution="log_uniform",
            lower=0.0,
            upper=1.0,
        )


def test_start_sweep_holds_outage_duration_fixed():
    base = ExperimentConfig()
    domain = ParameterDomain(
        name="outage_start_hours",
        unit="h",
        rationale="timing",
        values=(4.0, 6.0, 10.0),
        baseline=6.0,
    )

    trials, infeasible = oat_trials("ieee30-net3", base, [domain])

    assert infeasible == []
    assert [trial.varied["outage_start_hours"] for trial in trials] == [4.0, 10.0]
    for trial in trials:
        duration = (
            trial.config.repair_time_seconds
            - trial.config.outage_time_seconds
        ) / HOUR
        assert duration == pytest.approx(24.0)


def test_duration_sweep_holds_outage_start_fixed():
    base = ExperimentConfig()
    domain = ParameterDomain(
        name="outage_duration_hours",
        unit="h",
        rationale="duration",
        values=(6.0, 12.0, 24.0),
        baseline=24.0,
    )

    trials, _ = oat_trials("ieee30-net3", base, [domain])

    assert [trial.varied["outage_duration_hours"] for trial in trials] == [
        6.0,
        12.0,
    ]
    for trial in trials:
        assert trial.config.outage_hour == pytest.approx(6.0)


def test_infeasible_variation_is_recorded_not_dropped():
    base = ExperimentConfig()
    domain = ParameterDomain(
        name="outage_duration_hours",
        unit="h",
        rationale="duration",
        values=(24.0, 45.0),
        baseline=24.0,
    )

    trials, infeasible = oat_trials("ieee30-net3", base, [domain])

    assert trials == []
    assert len(infeasible) == 1
    assert infeasible[0].trial_id == "oat-outage_duration_hours-45p0"


def test_is_feasible_rejects_out_of_horizon_repair():
    base = ExperimentConfig()
    assert is_feasible(base, {"outage_duration_hours": 24.0})
    assert not is_feasible(base, {"outage_duration_hours": 45.0})


def test_apply_variation_rejects_unknown_parameter():
    with pytest.raises(ValueError, match="unsupported parameters"):
        apply_variation(ExperimentConfig(), {"nonsense": 1.0})


def test_baseline_trial_has_no_variations():
    base = ExperimentConfig()
    trial = baseline_trial("ieee30-net3", base)
    assert trial.varied == {}
    assert trial.config is base


# ---------------------------------------------------------------------------
# Sampling
# ---------------------------------------------------------------------------


def _sampling_domains() -> list[ParameterDomain]:
    return [
        ParameterDomain(
            name="outage_start_hours",
            unit="h",
            rationale="timing",
            values=(6.0,),
            baseline=6.0,
            distribution="uniform",
            lower=4.0,
            upper=10.0,
        ),
        ParameterDomain(
            name="required_pressure_m",
            unit="m",
            rationale="threshold",
            values=(20.0,),
            baseline=20.0,
            distribution="uniform",
            lower=15.0,
            upper=25.0,
        ),
        ParameterDomain(
            name="demand_model",
            unit="-",
            rationale="model",
            values=("PDD", "DDA"),
            baseline="PDD",
            distribution="categorical",
        ),
    ]


def test_quantized_sampling_snaps_to_the_requested_step():
    base = ExperimentConfig()
    domain = ParameterDomain(
        name="outage_start_hours",
        unit="h",
        rationale="timing",
        values=(6.0,),
        baseline=6.0,
        distribution="uniform",
        lower=3.0,
        upper=12.0,
        quantize=1.0,
    )

    specs = sample_specs("ieee30-net3", base, [domain], 9, 5)

    for spec in specs:
        start = spec.varied["outage_start_hours"]
        assert start == round(start)
        assert 3.0 <= start <= 12.0
        assert spec.config.outage_time_seconds == int(start * HOUR)


def test_quantize_must_be_positive():
    with pytest.raises(ValueError, match="quantize must be > 0"):
        ParameterDomain(
            name="outage_start_hours",
            unit="h",
            rationale="timing",
            values=(6.0,),
            baseline=6.0,
            quantize=0.0,
        )


def test_sampling_is_reproducible_for_a_master_seed():
    base = ExperimentConfig()
    first = sample_specs("ieee30-net3", base, _sampling_domains(), 8, 7)
    second = sample_specs("ieee30-net3", base, _sampling_domains(), 8, 7)

    assert [spec.varied for spec in first] == [spec.varied for spec in second]
    assert [spec.config.outage_time_seconds for spec in first] == [
        spec.config.outage_time_seconds for spec in second
    ]


def test_different_master_seed_changes_sampling():
    base = ExperimentConfig()
    first = sample_specs("ieee30-net3", base, _sampling_domains(), 8, 7)
    second = sample_specs("ieee30-net3", base, _sampling_domains(), 8, 8)
    assert [spec.varied for spec in first] != [spec.varied for spec in second]


def test_matched_setups_share_common_random_numbers():
    base = ExperimentConfig()
    left = sample_specs("ieee30-net3", base, _sampling_domains(), 6, 11)
    right = sample_specs("ieee30-ky4", base, _sampling_domains(), 6, 11)

    assert [spec.varied for spec in left] == [spec.varied for spec in right]
    assert [spec.trial_id for spec in left] == [spec.trial_id for spec in right]


def test_sample_specs_rejects_empty_design():
    with pytest.raises(ValueError, match="no domain"):
        sample_specs("ieee30-net3", ExperimentConfig(), [], 3, 1)
    with pytest.raises(ValueError, match="n_trials"):
        sample_specs(
            "ieee30-net3", ExperimentConfig(), _sampling_domains(), 0, 1
        )


# ---------------------------------------------------------------------------
# Trial execution
# ---------------------------------------------------------------------------


def test_successful_trial_records_full_horizon_metrics():
    reference = _mode_result(
        mean=0.95,
        minimum=0.9,
        deficit=0.5,
        score=0.99,
        points=[(0.0, 1.0), (48 * HOUR, 0.95)],
    )
    result = _mode_result(
        mean=0.8,
        minimum=0.5,
        deficit=2.0,
        score=0.7,
        points=[
            (0.0, 1.0),
            (6 * HOUR, 1.0),
            (12 * HOUR, 0.2),
            (30 * HOUR, 0.2),
            (36 * HOUR, 0.95),
            (48 * HOUR, 0.98),
        ],
    )

    outcome = run_trial(
        SimpleNamespace(),
        _spec(),
        runner=lambda setup, config: result,
        reference=reference,
    )

    assert outcome.status == STATUS_SUCCESS
    assert outcome.metrics is not None
    assert outcome.metrics["water_mean_availability"] == 0.8
    assert outcome.metrics["water_service_loss_vs_reference"] == pytest.approx(0.15)
    assert outcome.metrics["water_additional_deficit"] == pytest.approx(1.5)
    assert outcome.metrics["water_restoration_delay_seconds"] == pytest.approx(
        6 * HOUR
    )
    assert outcome.observed_service_reduction is True
    assert outcome.observed_interval_seconds == 48 * HOUR


def test_solver_failure_is_recorded_without_metrics():
    def runner(setup, config):
        raise _failure()

    outcome = run_trial(SimpleNamespace(), _spec(), runner=runner)

    assert outcome.status == STATUS_FAILED
    assert outcome.category == FailureCategory.SOLVER_NON_CONVERGENCE.value
    assert outcome.metrics is None
    assert outcome.failed_at_seconds == 21 * HOUR
    assert outcome.last_valid_seconds == 20 * HOUR
    assert outcome.observed_interval_seconds == 20 * HOUR
    assert "not zero service" in outcome.note


def test_unexpected_error_is_classified_not_swallowed():
    def runner(setup, config):
        raise RuntimeError("boom")

    outcome = run_trial(SimpleNamespace(), _spec(), runner=runner)

    assert outcome.status == STATUS_FAILED
    assert outcome.category == FailureCategory.UNEXPECTED_SOFTWARE_ERROR.value
    assert "boom" in outcome.note


def test_infeasible_spec_becomes_infeasible_outcome():
    base = ExperimentConfig()
    spec = InfeasibleSpec(
        trial_id="oat-x-1",
        setup_id="ieee30-net3",
        design="oat",
        varied={"outage_duration_hours": 45.0},
        reason="configuration rejected by ExperimentConfig",
    )

    outcome = spec.to_outcome(base)

    assert outcome.status == STATUS_INFEASIBLE
    assert outcome.category == FailureCategory.INVALID_CONFIGURATION.value
    assert outcome.metrics is None


def test_duplicate_experiment_ids_are_rejected():
    first = _outcome("same", STATUS_SUCCESS, 0.9)
    second = _outcome("same", STATUS_SUCCESS, 0.9)

    with pytest.raises(ValueError, match="duplicate experiment IDs"):
        ensure_unique_experiment_ids([first, second])


# ---------------------------------------------------------------------------
# Statistics and reporting
# ---------------------------------------------------------------------------


def test_describe_hand_checks():
    stats = describe([1.0, 2.0, 3.0, 4.0])

    assert stats is not None
    assert stats.n == 4
    assert stats.mean == pytest.approx(2.5)
    assert stats.std == pytest.approx((5.0 / 3.0) ** 0.5)
    assert stats.median == pytest.approx(2.5)
    assert stats.minimum == 1.0
    assert stats.maximum == 4.0
    assert stats.ci95_low < stats.mean < stats.ci95_high
    assert stats.ci_method == "student_t_95"


def test_describe_single_value_has_no_interval():
    stats = describe([3.0])
    assert stats is not None
    assert stats.std == 0.0
    assert stats.ci95_low is None
    assert stats.ci_method == "insufficient_replicates"


def test_describe_empty_sample_is_none():
    assert describe([]) is None


def test_summarise_separates_failures_and_infeasible():
    outcomes = [
        _outcome("a", STATUS_SUCCESS, 0.8),
        _outcome("b", STATUS_SUCCESS, 1.0),
        _outcome("c", STATUS_FAILED),
        _outcome("d", STATUS_INFEASIBLE),
    ]

    summary = summarise(outcomes, metric_names=["water_mean_availability"])

    assert summary.total == 4
    assert summary.successes == 2
    assert summary.failures == 1
    assert summary.infeasible == 1
    assert summary.failure_rate == pytest.approx(1.0 / 3.0)
    assert summary.metrics["water_mean_availability"].n == 2
    assert summary.metrics["water_mean_availability"].mean == pytest.approx(0.9)


def test_summarise_reports_failure_concentration():
    outcomes = [
        _outcome("a", STATUS_SUCCESS, 0.8, duration=12.0),
        _outcome("b", STATUS_FAILED, duration=6.0),
    ]

    summary = summarise(outcomes)

    counts = summary.failure_concentration["outage_duration_hours"]["12p0"]
    assert counts == {"success": 1, "failed": 0, "infeasible": 0}
    assert summary.failure_concentration["outage_duration_hours"]["6p0"] == {
        "success": 0,
        "failed": 1,
        "infeasible": 0,
    }


def test_summarise_failure_rate_zero_when_nothing_executed():
    summary = summarise([_outcome("a", STATUS_INFEASIBLE)])
    assert summary.failure_rate == 0.0
    assert summary.infeasible == 1


# ---------------------------------------------------------------------------
# Service restoration
# ---------------------------------------------------------------------------


def _curve(points: list[tuple[float, float]]) -> ServiceCurve:
    return ServiceCurve(
        service_id="water",
        points=[
            ServiceCurvePoint(simulation_time=time, availability=value)
            for time, value in points
        ],
    )


def test_restoration_delay_requires_sustained_recovery():
    curve = _curve(
        [(0.0, 1.0), (6 * HOUR, 1.0), (30 * HOUR, 0.2), (36 * HOUR, 0.95)]
    )
    assert service_restoration_delay(
        curve, repair_seconds=30 * HOUR
    ) == pytest.approx(6 * HOUR)


def test_restoration_delay_ignores_recovered_sample_followed_by_dip():
    curve = _curve(
        [
            (0.0, 1.0),
            (30 * HOUR, 0.2),
            (34 * HOUR, 0.95),
            (38 * HOUR, 0.3),
            (48 * HOUR, 0.97),
        ]
    )
    assert service_restoration_delay(
        curve, repair_seconds=30 * HOUR
    ) == pytest.approx(18 * HOUR)


def test_restoration_delay_none_when_never_recovered():
    curve = _curve([(0.0, 1.0), (30 * HOUR, 0.2), (48 * HOUR, 0.4)])
    assert service_restoration_delay(curve, repair_seconds=30 * HOUR) is None


def test_restoration_delay_none_when_no_sample_after_repair():
    curve = _curve([(0.0, 1.0), (20 * HOUR, 1.0)])
    assert service_restoration_delay(curve, repair_seconds=30 * HOUR) is None
