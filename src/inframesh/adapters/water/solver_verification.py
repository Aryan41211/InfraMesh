"""Solver-result verification for the water adapter.

Extracts genuine, time-indexed WNTR solver output and compares it against
the operating condition the coordinator requested. This keeps WNTR-specific
result structures out of the coordinator: the adapter owns domain-specific
interpretation and the coordinator consumes standardized verification
results.

Design rules:

* Never treat a missing solver result as successful verification.
* Never treat ``initial_status`` (configuration) as a solver result.
* Distinguish solver not executed, solver failed, solver completed with
  missing output, and solver completed with matching or mismatching
  status.
* Map WNTR result timestamps (numeric seconds relative to the macro-step
  start) to the coordinator's absolute simulation clock.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Optional

from inframesh.adapters.water.solver_execution import (
    WaterSolverFailureCategory,
    classify_solver_error_code,
)
from inframesh.domain.port import ConditionLifecycleState


LINK_STATUS_OPEN = 1
LINK_STATUS_CLOSED = 0


@dataclass(frozen=True)
class SolverVerificationResult:
    """Structured result of verifying one condition against solver output.

    Attributes:
        link_name: WNTR link name the condition targets.
        expected_enabled: expected pump enabled state (True = open).
        solver_executed: True if the hydraulic solver ran for the step.
        solver_error_code: WNTR result status code. WNTR 1.5.0 leaves this
            ``None`` on success and uses ``0`` for ``ResultsStatus.error``;
            ``1`` is ``ResultsStatus.converged``.
        status_available: True if a time-indexed status series exists for
            the link.
        status_series: solver-reported status values across the step's
            timesteps (1 = open, 0 = closed), or None.
        timesteps: absolute simulation times (seconds) for each status
            sample, or None.
        solver_state: consolidated solver-reported state (True = open,
            False = closed), or None when unavailable.
        configuration_state: configured initial_status state, or None.
        verification_passed: True only when the solver executed, produced
            status for the link, and every sampled timestep matches the
            expected state.
        failure_reason: machine-readable reason for a failed or unavailable
            verification, or None.
        lifecycle_state: the :class:`ConditionLifecycleState` this result
            maps to.
        verification_level: deepest verification level achieved (0-5).
    """

    link_name: str
    expected_enabled: bool
    solver_executed: bool = False
    solver_error_code: Optional[int] = None
    status_available: bool = False
    status_series: Optional[list[int]] = None
    timesteps: Optional[list[float]] = None
    solver_state: Optional[bool] = None
    configuration_state: Optional[bool] = None
    verification_passed: bool = False
    failure_reason: Optional[str] = None
    lifecycle_state: ConditionLifecycleState = ConditionLifecycleState.RECEIVED
    verification_level: int = 0


def solver_status_open(value: Any) -> bool:
    """Return True if a WNTR link-status value represents an open link."""
    return float(value) == LINK_STATUS_OPEN


def map_solver_timestamp(simulation_time: float, result_time: float) -> float:
    """Map a WNTR result timestamp to the absolute simulation clock.

    WNTR reports timestamps as numeric seconds relative to the start of
    the macro step (``pattern_start``). The coordinator clock is absolute
    simulation time, so the absolute time is ``simulation_time +
    result_time``.
    """
    return float(simulation_time) + float(result_time)


def extract_link_status(results: Any, link_name: str) -> Any:
    """Return the time-indexed link-status series for a link, or None.

    WNTR exposes link status via ``results.link["status"]``: a DataFrame
    indexed by simulation seconds with one column per link. Values are
    ``1`` (open) and ``0`` (closed).
    """
    try:
        link_status = results.link["status"]
    except (AttributeError, KeyError, TypeError):
        return None
    if link_status is None or link_name not in link_status.columns:
        return None
    return link_status[link_name]


def verify_pump_status(
    results: Any,
    wn: Any,
    link_name: str,
    expected_enabled: bool,
    simulation_time: float,
    timestep: int,
    configuration_state: Optional[bool] = None,
    solver_error_code: Optional[int] = None,
    solver_warnings: Iterable[Any] = (),
) -> SolverVerificationResult:
    """Verify a pump operating condition against time-indexed solver output.

    Reads ``results.link["status"]`` (the genuine solver result, not the
    configured ``initial_status``) and compares every sampled timestep
    against the expected enabled state.

    WNTR's status convention is fixed: ``error_code=None`` is success,
    ``error_code=0`` is ``ResultsStatus.error``, and ``error_code=1`` is
    ``ResultsStatus.converged``. Solver warnings are passed to the shared
    classifier so a typed non-convergence marker is preserved.
    """
    # The verification phase is only reached when the bounded solver
    # boundary returned a result, but the WNTR result status still has to
    # be checked before any output can be trusted.
    solver_executed = True
    solver_status = classify_solver_error_code(solver_error_code, solver_warnings)

    if solver_status is not WaterSolverFailureCategory.SUCCESS:
        return SolverVerificationResult(
            link_name=link_name,
            expected_enabled=expected_enabled,
            solver_executed=solver_executed,
            solver_error_code=solver_error_code,
            status_available=False,
            solver_state=None,
            configuration_state=configuration_state,
            verification_passed=False,
            failure_reason=(
                f"hydraulic solver did not complete successfully for "
                f"link {link_name}: {solver_status.value} "
                f"(error_code={solver_error_code})"
            ),
            lifecycle_state=ConditionLifecycleState.SOLVER_FAILED,
            verification_level=2,
        )

    status_series = extract_link_status(results, link_name)
    if status_series is None or len(status_series) == 0:
        return SolverVerificationResult(
            link_name=link_name,
            expected_enabled=expected_enabled,
            solver_executed=solver_executed,
            solver_error_code=solver_error_code,
            status_available=False,
            solver_state=None,
            configuration_state=configuration_state,
            verification_passed=False,
            failure_reason=(
                f"solver status output unavailable for link {link_name}"
            ),
            lifecycle_state=ConditionLifecycleState.RESULT_UNAVAILABLE,
            verification_level=3,
        )

    values = [int(round(float(v))) for v in status_series.tolist()]
    times = [
        map_solver_timestamp(simulation_time, float(t))
        for t in status_series.index.tolist()
    ]
    expected_int = 1 if expected_enabled else 0
    all_match = all(v == expected_int for v in values)

    solver_state = bool(values[0]) if values else None
    passed = all_match and len(values) > 0

    return SolverVerificationResult(
        link_name=link_name,
        expected_enabled=expected_enabled,
        solver_executed=solver_executed,
        solver_error_code=solver_error_code,
        status_available=True,
        status_series=values,
        timesteps=times,
        solver_state=solver_state,
        configuration_state=configuration_state,
        verification_passed=passed,
        failure_reason=(
            None
            if passed
            else (
                f"solver status for link {link_name} is {values}, "
                f"expected {'open' if expected_enabled else 'closed'} "
                f"({expected_int}) across {len(values)} sampled timesteps"
            )
        ),
        lifecycle_state=(
            ConditionLifecycleState.VERIFIED if passed
            else ConditionLifecycleState.VERIFICATION_FAILED
        ),
        verification_level=4 if passed else 3,
    )
