"""Tests for recovery metric definitions and unit handling."""

from __future__ import annotations

import pytest

from inframesh.recovery.metrics import (
    RecoveryMeasurement,
    compute_recovery_metrics,
    repair_hours_to_seconds,
)


def test_repair_hours_convert_to_seconds_at_measurement_boundary() -> None:
    assert repair_hours_to_seconds(1.5) == pytest.approx(5400.0)
    assert repair_hours_to_seconds(0.0) == 0.0
    with pytest.raises(ValueError, match="non-negative"):
        repair_hours_to_seconds(-1.0)


def test_physical_completion_is_not_service_restoration() -> None:
    metrics = compute_recovery_metrics(
        [
            RecoveryMeasurement(
                task_id="task:1",
                failure_time_seconds=100.0,
                physical_completion_seconds=200.0,
                service_restored=False,
            )
        ],
        horizon_seconds=400.0,
    )

    assert metrics.physical_repair_seconds == pytest.approx(100.0)
    assert metrics.verified_service_restoration_seconds == 0.0
    assert metrics.unresolved_restorations == ["task:1"]
    assert metrics.censored_task_count == 1
    assert metrics.unresolved_downtime_seconds == pytest.approx(300.0)
    assert metrics.total_service_downtime_seconds == pytest.approx(300.0)


def test_verified_service_restoration_uses_explicit_timestamp() -> None:
    metrics = compute_recovery_metrics(
        [
            RecoveryMeasurement(
                task_id="task:1",
                failure_time_seconds=100.0,
                physical_completion_seconds=200.0,
                service_restoration_seconds=250.0,
                service_restored=True,
            )
        ],
        horizon_seconds=400.0,
    )

    assert metrics.verified_service_restoration_seconds == pytest.approx(150.0)
    assert metrics.unresolved_restorations == []
    assert metrics.double_counted_tasks == []


def test_downtime_is_not_double_counted() -> None:
    metrics = compute_recovery_metrics(
        [
            RecoveryMeasurement(
                task_id="task:1",
                failure_time_seconds=100.0,
                physical_completion_seconds=200.0,
                service_restoration_seconds=200.0,
                service_restored=True,
            )
        ],
        horizon_seconds=400.0,
    )

    assert metrics.total_service_downtime_seconds == pytest.approx(100.0)
    assert metrics.double_counted_tasks == []


def test_restoration_before_completion_is_rejected() -> None:
    with pytest.raises(ValueError, match="service restoration"):
        compute_recovery_metrics(
            [
                RecoveryMeasurement(
                    task_id="task:1",
                    failure_time_seconds=100.0,
                    physical_completion_seconds=200.0,
                    service_restoration_seconds=150.0,
                    service_restored=True,
                )
            ],
            horizon_seconds=400.0,
        )


def test_metrics_are_deterministic_regardless_of_input_order() -> None:
    records = [
        RecoveryMeasurement("task:b", 0.0, 20.0, 30.0, True),
        RecoveryMeasurement("task:a", 10.0, 15.0, 25.0, True),
    ]
    first = compute_recovery_metrics(records, 100.0)
    second = compute_recovery_metrics(list(reversed(records)), 100.0)

    assert first == second


def test_all_unverified_measurements_are_censored_at_horizon() -> None:
    """No service restoration is invented when no measurements are verified."""
    metrics = compute_recovery_metrics(
        [
            RecoveryMeasurement("task:a", 100.0, 150.0),
            RecoveryMeasurement("task:b", 250.0, 400.0),
        ],
        horizon_seconds=500.0,
    )

    assert metrics.verified_restorations == 0
    assert metrics.verified_service_restoration_seconds == 0.0
    assert metrics.unresolved_restorations == ["task:a", "task:b"]
    assert metrics.censored_task_count == 2
    assert metrics.unresolved_downtime_seconds == pytest.approx(650.0)
    assert metrics.total_service_downtime_seconds == pytest.approx(650.0)


def test_mixed_verified_and_unverified_downtime_is_additive() -> None:
    """Verified and censored downtime contributions are combined once."""
    metrics = compute_recovery_metrics(
        [
            RecoveryMeasurement("task:a", 0.0, 20.0, 30.0, True),
            RecoveryMeasurement("task:b", 40.0, 60.0),
        ],
        horizon_seconds=100.0,
    )

    assert metrics.physical_repair_seconds == pytest.approx(40.0)
    assert metrics.verified_service_restoration_seconds == pytest.approx(30.0)
    assert metrics.unresolved_downtime_seconds == pytest.approx(60.0)
    assert metrics.total_service_downtime_seconds == pytest.approx(90.0)
    assert metrics.unresolved_restorations == ["task:b"]


def test_restoration_after_horizon_is_censored_not_verified() -> None:
    """Evidence outside the observation window is not counted as restored."""
    metrics = compute_recovery_metrics(
        [
            RecoveryMeasurement(
                "task:a",
                failure_time_seconds=10.0,
                physical_completion_seconds=50.0,
                service_restoration_seconds=120.0,
                service_restored=True,
            )
        ],
        horizon_seconds=100.0,
    )

    assert metrics.verified_restorations == 0
    assert metrics.verified_service_restoration_seconds == 0.0
    assert metrics.unresolved_restorations == ["task:a"]
    assert metrics.unresolved_downtime_seconds == pytest.approx(90.0)


def test_invalid_measurement_timelines_are_rejected() -> None:
    """Invalid recovery evidence fails loudly at construction time."""
    with pytest.raises(ValueError, match="non-negative"):
        RecoveryMeasurement("task:a", -1.0, 10.0)
    with pytest.raises(ValueError, match="precede failure"):
        RecoveryMeasurement("task:a", 10.0, 5.0)
    with pytest.raises(ValueError, match="explicit timestamp"):
        RecoveryMeasurement("task:a", 0.0, 5.0, service_restored=True)
    with pytest.raises(ValueError, match="horizon_seconds"):
        compute_recovery_metrics([], horizon_seconds=-1.0)
