"""Numerical-integrity tests for validated WNTR step results."""

from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
import pytest

from inframesh.adapters.water.solver_execution import (
    WaterSolverError,
    WaterSolverFailureCategory,
)
from inframesh.adapters.water.solver_results import (
    junction_port_availability,
    validate_solver_step,
)

JUNCTION = "j1"


class _DemandSeries:
    def __init__(self, value: float) -> None:
        self.value = value

    def at(self, _time: float) -> float:
        return self.value


def _make_wn(required: float = 1.0):
    return SimpleNamespace(
        junction_name_list=[JUNCTION],
        get_node=lambda _name: SimpleNamespace(
            demand_timeseries_list=_DemandSeries(required)
        ),
    )


def _make_results(
    *,
    delivered: float = 0.5,
    pressure: float = 20.0,
    head: float = 30.0,
    error_code=None,
    index=(3600.0,),
):
    demand = pd.DataFrame({JUNCTION: [delivered]}, index=list(index))
    pressure_frame = pd.DataFrame({JUNCTION: [pressure]}, index=list(index))
    head_frame = pd.DataFrame({JUNCTION: [head]}, index=list(index))
    return SimpleNamespace(
        error_code=error_code,
        time=list(index),
        node={
            "demand": demand,
            "pressure": pressure_frame,
            "head": head_frame,
        },
        link={},
    )


def _validate(results, wn=None, warnings=()):
    return validate_solver_step(
        results=results,
        wn=wn if wn is not None else _make_wn(),
        simulation_time=0.0,
        step_seconds=3600,
        required_pressure_m=20.0,
        solver_warnings=warnings,
    )


def test_valid_result_derives_bounded_service_ratio():
    audit = _validate(_make_results(delivered=0.25))

    assert audit.service_availability == pytest.approx(0.25)
    assert audit.delivered_demand_m3s == pytest.approx(0.25)
    assert audit.required_demand_m3s == pytest.approx(1.0)
    assert audit.solver_status is WaterSolverFailureCategory.SUCCESS
    assert audit.junction_pressure_m[JUNCTION] == pytest.approx(20.0)


def test_over_delivery_is_clamped_to_full_service():
    audit = _validate(_make_results(delivered=2.0))
    assert audit.service_availability == 1.0


def test_zero_required_demand_with_zero_delivery_is_valid_service():
    audit = _validate(
        _make_results(delivered=0.0), wn=_make_wn(required=0.0)
    )

    assert audit.required_demand_m3s == 0.0
    assert audit.service_availability == 1.0


def test_zero_required_demand_with_delivery_is_rejected():
    with pytest.raises(WaterSolverError, match="zero required demand"):
        _validate(_make_results(delivered=0.1), wn=_make_wn(required=0.0))


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), -float("inf")])
def test_non_finite_demand_is_rejected(bad_value):
    with pytest.raises(WaterSolverError, match="non-finite|not finite"):
        _validate(_make_results(delivered=bad_value))


def test_non_finite_pressure_is_rejected():
    with pytest.raises(WaterSolverError, match="non-finite|not finite"):
        _validate(_make_results(pressure=float("nan")))


def test_missing_junction_column_is_rejected():
    results = _make_results()
    results.node["pressure"] = pd.DataFrame(
        {"other": [20.0]}, index=[3600.0]
    )

    with pytest.raises(WaterSolverError, match="missing junction columns"):
        _validate(results)


def test_wntr_error_code_zero_is_never_success():
    with pytest.raises(WaterSolverError) as exc_info:
        _validate(_make_results(error_code=0))

    assert (
        exc_info.value.category
        is WaterSolverFailureCategory.EXECUTION_ERROR
    )


def test_wntr_non_convergence_warning_is_preserved():
    with pytest.raises(WaterSolverError) as exc_info:
        _validate(
            _make_results(error_code=0),
            warnings=["Simulation did not converge; maximum iterations reached"],
        )

    assert (
        exc_info.value.category
        is WaterSolverFailureCategory.NON_CONVERGENCE
    )
    assert "maximum iterations reached" in str(exc_info.value)


def test_partial_step_result_is_rejected():
    results = _make_results(index=(0.0,))

    with pytest.raises(WaterSolverError, match="did not complete the macro step"):
        _validate(results)


def test_time_series_length_mismatch_is_rejected():
    results = _make_results()
    results.time = [1800.0, 3600.0]

    with pytest.raises(WaterSolverError, match="does not match demand rows"):
        _validate(results)


def test_negative_required_demand_is_rejected():
    with pytest.raises(WaterSolverError, match="negative"):
        _validate(_make_results(), wn=_make_wn(required=-1.0))


def test_missing_demand_result_is_rejected():
    results = _make_results()
    results.node["demand"] = None

    with pytest.raises(WaterSolverError, match="no demand or pressure results"):
        _validate(results)


def test_junction_port_availability_uses_validated_pressure():
    audit = _validate(_make_results(pressure=19.999))

    availability = junction_port_availability(
        audit, {"port:j1": JUNCTION}, required_pressure_m=20.0
    )

    assert availability["port:j1"] == 0.0
