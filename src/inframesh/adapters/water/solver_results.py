"""Numerical integrity checks for WNTR step results.

Service scoring and resilience metrics must only consume solver output that
is complete, finite and interpretable. This module owns those checks so the
water adapter cannot silently turn a failed or malformed WNTR result into a
successful service value.

Zero-demand semantics are explicit: when required demand is zero, delivering
zero is a valid fully-served state (``1.0``). A non-zero delivery with zero
required demand, or any non-finite/negative demand, is rejected.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable

import numpy as np

from inframesh.adapters.water.solver_execution import (
    WaterSolverError,
    WaterSolverFailureCategory,
    classify_solver_error_code,
)

ZERO_DEMAND_TOLERANCE = 1e-9
STEP_OFFSET_TOLERANCE_SECONDS = 1e-6


@dataclass(frozen=True)
class SolverStepAudit:
    """Validated numerical state at the end of one water macro step."""

    error_code: Any
    solver_status: WaterSolverFailureCategory
    row_count: int
    last_solved_offset_seconds: float
    delivered_demand_m3s: float
    required_demand_m3s: float
    service_availability: float
    junction_pressure_m: dict[str, float]
    solver_warnings: tuple[str, ...] = ()


def _get(mapping: Any, key: str) -> Any:
    """Read a key from WNTR's mapping-like result containers."""
    if mapping is None:
        return None
    try:
        return mapping[key]
    except (AttributeError, KeyError, TypeError):
        return getattr(mapping, key, None)


def _solver_status_name(error_code: Any) -> str:
    """Return WNTR's result-status name without importing the solver."""
    if error_code is None:
        return "converged (error_code unset on success)"
    try:
        code = int(error_code)
    except (TypeError, ValueError):
        return f"unrecognised code {error_code!r}"
    return {0: "error", 1: "converged"}.get(code, f"unrecognised code {code}")


def _messages(warnings: Iterable[Any]) -> list[str]:
    return [str(item) for item in warnings if item is not None]


def _warning_suffix(messages: list[str]) -> str:
    if not messages:
        return ""
    return "; solver warnings: " + " | ".join(messages)


def _finite_float(value: Any, label: str) -> float:
    """Convert ``value`` to a finite float or raise a typed validation error."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise WaterSolverError(
            WaterSolverFailureCategory.INVALID_OUTPUT,
            f"{label} is not numeric: {value!r}",
        ) from exc
    if not math.isfinite(number):
        raise WaterSolverError(
            WaterSolverFailureCategory.INVALID_OUTPUT,
            f"{label} is not finite: {value!r}",
        )
    return number


def _require_finite_frame(frame: Any, label: str) -> None:
    """Reject NaN/infinite values anywhere in a result DataFrame."""
    try:
        values = np.asarray(frame.to_numpy(dtype=float), dtype=float)
    except (AttributeError, TypeError, ValueError) as exc:
        raise WaterSolverError(
            WaterSolverFailureCategory.INVALID_OUTPUT,
            f"{label} is not a numeric solver result table",
        ) from exc
    if values.size == 0 or not np.isfinite(values).all():
        raise WaterSolverError(
            WaterSolverFailureCategory.INVALID_OUTPUT,
            f"{label} contains missing or non-finite values",
        )


def validate_solver_step(
    results: Any,
    wn: Any,
    simulation_time: float,
    step_seconds: int,
    required_pressure_m: float,
    solver_warnings: Iterable[Any] = (),
) -> SolverStepAudit:
    """Validate one WNTR result object and derive its end-of-step service.

    Raises:
        WaterSolverError: if the solver status, result structure, timestep
            coverage or numerical values are invalid.
    """
    warning_messages = _messages(solver_warnings)
    suffix = _warning_suffix(warning_messages)
    error_code = getattr(results, "error_code", None)
    solver_status = classify_solver_error_code(error_code, warning_messages)
    if solver_status is not WaterSolverFailureCategory.SUCCESS:
        raise WaterSolverError(
            solver_status,
            f"WNTR status={_solver_status_name(error_code)} "
            f"({solver_status.value}) at t={simulation_time} "
            f"(error_code={error_code}); solver output cannot be scored."
            f"{suffix}",
        )

    node_results = _get(results, "node")
    demand = _get(node_results, "demand")
    pressure = _get(node_results, "pressure")
    head = _get(node_results, "head")
    solved_times = getattr(results, "time", None)

    junction_names = list(getattr(wn, "junction_name_list", []) or [])
    if not junction_names:
        raise WaterSolverError(
            WaterSolverFailureCategory.INVALID_OUTPUT,
            "WNTR network contains no junctions; service cannot be scored"
            f"{suffix}",
        )
    if demand is None or pressure is None:
        raise WaterSolverError(
            WaterSolverFailureCategory.MISSING_RESULT,
            "WNTR returned no demand or pressure results at t="
            f"{simulation_time}; no service state can be derived for this "
            f"macro step.{suffix}",
        )

    missing_demand = [name for name in junction_names if name not in demand.columns]
    missing_pressure = [
        name for name in junction_names if name not in pressure.columns
    ]
    if missing_demand or missing_pressure:
        raise WaterSolverError(
            WaterSolverFailureCategory.INVALID_OUTPUT,
            "WNTR result is missing junction columns: "
            f"demand={missing_demand}, pressure={missing_pressure}{suffix}",
        )

    row_count = len(demand)
    if row_count == 0 or len(pressure) != row_count:
        raise WaterSolverError(
            WaterSolverFailureCategory.MISSING_RESULT,
            f"WNTR returned no hydraulic results at t={simulation_time} "
            f"(error_code={error_code}); no service state can be derived "
            f"for this macro step.{suffix}",
        )
    if solved_times is None or len(solved_times) != row_count:
        raise WaterSolverError(
            WaterSolverFailureCategory.INVALID_OUTPUT,
            "WNTR result time series does not match demand rows at t="
            f"{simulation_time}: times={len(solved_times or [])}, "
            f"rows={row_count}{suffix}",
        )

    last_solved_offset = _finite_float(
        list(solved_times)[-1], "last solved WNTR timestep"
    )
    expected_offset = float(step_seconds)
    if abs(last_solved_offset - expected_offset) > STEP_OFFSET_TOLERANCE_SECONDS:
        raise WaterSolverError(
            WaterSolverFailureCategory.INVALID_OUTPUT,
            f"WNTR did not complete the macro step at t={simulation_time}: "
            f"error_code={error_code} (status="
            f"{solver_status.value}), rows={row_count}, last solved offset="
            f"{last_solved_offset!r}, expected offset={expected_offset}. "
            f"Partial-step results are not a valid end-of-step service "
            f"state.{suffix}",
        )

    _require_finite_frame(demand, "WNTR demand results")
    _require_finite_frame(pressure, "WNTR pressure results")
    if head is not None:
        _require_finite_frame(head, "WNTR head results")

    required_pressure = _finite_float(
        required_pressure_m, "required pressure configuration"
    )
    if required_pressure < 0.0:
        raise WaterSolverError(
            WaterSolverFailureCategory.INVALID_OUTPUT,
            "required pressure configuration must be non-negative: "
            f"{required_pressure_m!r}",
        )

    junction_pressure_m: dict[str, float] = {}
    for name in junction_names:
        junction_pressure_m[name] = _finite_float(
            pressure[name].iloc[-1], f"pressure for junction {name}"
        )

    required_demand = 0.0
    for name in junction_names:
        node = wn.get_node(name)
        timeseries = getattr(node, "demand_timeseries_list", None)
        if timeseries is None:
            raise WaterSolverError(
                WaterSolverFailureCategory.INVALID_OUTPUT,
                f"junction {name} has no demand_timeseries_list",
            )
        try:
            base_demand = timeseries.at(simulation_time + float(step_seconds))
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise WaterSolverError(
                WaterSolverFailureCategory.INVALID_OUTPUT,
                f"demand for junction {name} cannot be evaluated at "
                f"t={simulation_time + float(step_seconds)}",
            ) from exc
        value = _finite_float(base_demand, f"required demand for junction {name}")
        if value < 0.0:
            raise WaterSolverError(
                WaterSolverFailureCategory.INVALID_OUTPUT,
                f"required demand for junction {name} is negative: {value}",
            )
        required_demand += value

    delivered_demand = _finite_float(
        demand[junction_names].iloc[-1].sum(), "delivered demand"
    )
    if delivered_demand < -ZERO_DEMAND_TOLERANCE:
        raise WaterSolverError(
            WaterSolverFailureCategory.INVALID_OUTPUT,
            f"delivered demand is negative: {delivered_demand}",
        )

    if required_demand <= ZERO_DEMAND_TOLERANCE:
        if abs(delivered_demand) > ZERO_DEMAND_TOLERANCE:
            raise WaterSolverError(
                WaterSolverFailureCategory.INVALID_OUTPUT,
                "non-zero delivered demand with zero required demand: "
                f"delivered={delivered_demand}, required={required_demand}",
            )
        service_availability = 1.0
    else:
        service_availability = min(
            1.0, max(0.0, delivered_demand) / required_demand
        )

    return SolverStepAudit(
        error_code=error_code,
        solver_status=solver_status,
        row_count=row_count,
        last_solved_offset_seconds=last_solved_offset,
        delivered_demand_m3s=delivered_demand,
        required_demand_m3s=required_demand,
        service_availability=service_availability,
        junction_pressure_m=junction_pressure_m,
        solver_warnings=tuple(warning_messages),
    )


def junction_port_availability(
    audit: SolverStepAudit,
    junction_name_by_port: dict[Any, str],
    required_pressure_m: float,
) -> dict[Any, float]:
    """Derive binary junction-port availability from validated pressures."""
    availability: dict[Any, float] = {}
    for port_id, junction_name in junction_name_by_port.items():
        pressure = audit.junction_pressure_m.get(junction_name)
        if pressure is None:  # pragma: no cover - guarded by validation
            raise WaterSolverError(
                WaterSolverFailureCategory.INVALID_OUTPUT,
                f"no validated pressure for junction {junction_name}",
            )
        availability[port_id] = (
            1.0 if pressure >= float(required_pressure_m) else 0.0
        )
    return availability
