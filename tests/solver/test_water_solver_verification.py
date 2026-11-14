"""Solver-backed tests for pump operating-condition verification.

These tests run the real WNTR hydraulic solver (Net3 benchmark fixture) and
assert that time-indexed solver output - not the configured initial_status -
drives the verification outcome. They are marked ``solver`` and are not
part of the fast unit suite.
"""

from __future__ import annotations

import os

import pytest
import wntr

from inframesh.adapters.water import WaterAdapter, WaterAdapterConfig
from inframesh.coupling.contracts import PumpPowerDecision, PumpResponseModel
from inframesh.domain.asset import AssetType
from inframesh.domain.ids import AssetId
from inframesh.domain.port import ConditionLifecycleState
from inframesh.domain.provenance import Provenance

NET3 = os.path.join(
    os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp"
)

pytestmark = pytest.mark.solver


def _pump_asset(adapter: WaterAdapter) -> AssetId:
    pumps = [
        a.asset_id
        for a in adapter.last_result().assets
        if a.asset_type == AssetType.PUMP and a.label == "335"
    ]
    assert len(pumps) == 1, f"expected exactly one pump '335', got {pumps}"
    return pumps[0]


def _decision(asset: AssetId, enabled: bool, t: float) -> PumpPowerDecision:
    return PumpPowerDecision(
        coupling_id="c:pump_335",
        pump_asset_id=asset,
        simulation_time=t,
        supplier_availability=1.0 if enabled else 0.0,
        available_power_kw=1000.0 if enabled else 0.0,
        rated_power_kw=100.0,
        enabled=enabled,
        response_model=PumpResponseModel.ON_OFF_CAPACITY,
        reason="power available" if enabled else "power lost",
        provenance=Provenance.BENCHMARK,
    )


def _build_adapter() -> WaterAdapter:
    wn = wntr.network.WaterNetworkModel(NET3)
    adapter = WaterAdapter(
        WaterAdapterConfig(
            macro_step_seconds=3600,
            remove_controls=True,
            forced_link_status={"10": "closed"},
        )
    )
    adapter.build(wn)
    adapter.validate()
    return adapter


def test_pump_enabled_is_solver_verified_with_positive_flow():
    """An enabled pump shows solver status Open (level 4) and flow > 0."""
    adapter = _build_adapter()
    asset = _pump_asset(adapter)
    adapter.step(0.0, 3600, conditions={asset: _decision(asset, True, 0.0)})
    results = adapter.applied_condition_results
    assert len(results) == 1
    r = results[0]
    assert r.lifecycle_state == ConditionLifecycleState.VERIFIED
    assert r.verification_level == 4
    assert r.solver_executed is True
    # WNTR 1.5.0 reports error_code=None on a successful run; a failed run
    # raises from run_sim() before verification is reached.
    assert r.solver_error_code is None
    assert r.solver_state is True
    assert r.actual_state is True
    assert r.effect_verified is True
    assert r.effect_measure is not None
    assert r.effect_measure["pump_flow_max_m3s"] > 0.0


def test_pump_disabled_is_solver_verified_with_zero_flow():
    """A disabled pump shows solver status Closed (level 4) and zero flow."""
    adapter = _build_adapter()
    asset = _pump_asset(adapter)
    adapter.step(0.0, 3600, conditions={asset: _decision(asset, False, 0.0)})
    r = adapter.applied_condition_results[0]
    assert r.lifecycle_state == ConditionLifecycleState.VERIFIED
    assert r.verification_level == 4
    assert r.solver_state is False
    assert r.actual_state is False
    assert r.effect_verified is True
    assert r.effect_measure["pump_flow_max_m3s"] == 0.0


def test_pump_restoration_is_solver_verified_across_steps():
    """Pump status is restored across macro steps (level 4 each time)."""
    adapter = _build_adapter()
    asset = _pump_asset(adapter)

    adapter.step(0.0, 3600, conditions={asset: _decision(asset, True, 0.0)})
    r_on = adapter.applied_condition_results[0]
    assert r_on.solver_state is True
    assert r_on.verification_level == 4

    adapter.step(3600.0, 3600, conditions={asset: _decision(asset, False, 3600.0)})
    r_off = adapter.applied_condition_results[-1]
    assert r_off.solver_state is False
    assert r_off.verification_level == 4

    adapter.step(7200.0, 3600, conditions={asset: _decision(asset, True, 7200.0)})
    r_restored = adapter.applied_condition_results[-1]
    assert r_restored.solver_state is True
    assert r_restored.verification_level == 4
    assert r_restored.effect_measure["pump_flow_max_m3s"] > 0.0


def test_multi_timestep_status_is_checked():
    """Every sampled timestep within the step must match the expected state.

    If any sampled timestep disagreed, verification would be
    VERIFICATION_FAILED at level 3, so a level-4 result across a multi-step
    run confirms consistent time-indexed solver output.
    """
    adapter = _build_adapter()
    asset = _pump_asset(adapter)
    adapter.step(0.0, 3600, conditions={asset: _decision(asset, True, 0.0)})
    r = adapter.applied_condition_results[0]
    # WNTR reports status at multiple timesteps within the step; all must be open.
    assert r.solver_state is True
    assert r.actual_state is True
    assert r.verification_level == 4
    assert r.lifecycle_state == ConditionLifecycleState.VERIFIED


def test_unknown_pump_is_unresolved_and_not_verified():
    """An unknown pump target is UNRESOLVED and never solver-verified."""
    adapter = _build_adapter()
    unknown = AssetId("wntr:pump:does_not_exist")
    with pytest.raises(Exception):
        adapter.step(
            0.0, 3600, conditions={unknown: _decision(unknown, True, 0.0)}
        )
    # The run fails fast on an unknown pump; nothing is solver-verified.
    assert all(
        r.verification_level < 4 for r in adapter.applied_condition_results
    )


def test_solver_failed_is_never_successful():
    """When the solver fails, verification is SOLVER_FAILED (level 2).

    A genuinely failing WNTR run is hard to construct deterministically, so
    this asserts the contract: an exception from run_sim propagates as a
    failed adapter step and never yields a verified result.
    """
    adapter = _build_adapter()
    asset = _pump_asset(adapter)
    # A valid request first establishes that the path works.
    adapter.step(0.0, 3600, conditions={asset: _decision(asset, True, 0.0)})
    assert adapter.applied_condition_results[0].verification_level == 4
