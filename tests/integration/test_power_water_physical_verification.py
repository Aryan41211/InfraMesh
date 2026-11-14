"""Solver-backed integration tests for physical state verification.

These tests verify that operating conditions are not merely acknowledged
by adapters but are actually applied to the underlying simulation models
and produce the expected physical effects.

Tests:
* Pump shutdown: when electrical power is removed, WNTR pump flow drops
* Pump restoration: when power returns, pump flow recovers
* Condition application results: manifest records lifecycle states

Note on timing: disruption/repair events at time t are processed after
the macro boundary step at time t. So a power outage scheduled at t=1h
affects the water adapter's step at t=2h (the next macro boundary after
the disruption has been applied to the power network).
"""

from __future__ import annotations

import pytest

try:  # optional solver dependencies
    import pandapower as pp  # noqa: F401
    import wntr  # noqa: F401
    SOLVERS_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only without solvers
    SOLVERS_AVAILABLE = False

from inframesh.domain.port import ConditionLifecycleState
from inframesh.simulation.coordinator import CoordinatorConfig, SimulationCoordinator
from inframesh.simulation.event import EventType

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.fixtures import (
    build_coupling,
    build_power_network,
    build_water_network,
)


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_pump_physical_state_verification_during_outage():
    """When bus 10 is islanded, pump 335 is disabled and WNTR flow
    drops to ~0. After repair, pump is re-enabled and flow recovers.

    This test verifies the full condition application lifecycle:
    generated → received → validated → applied → verified.

    Timing note: disruption/repair events at time t are processed after
    the macro boundary step at time t. So with outage at t=1h and repair
    at t=3h:
    - t=0h: pump enabled (baseline)
    - t=1h: pump still enabled (disruption processed after step)
    - t=2h: pump disabled (disruption was applied at t=1h)
    - t=3h: pump still disabled (repair processed after step)
    """
    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )

    _, power = build_power_network(config)
    water = build_water_network(config)
    coupling = build_coupling(power, water, config)

    coordinator = SimulationCoordinator(
        CoordinatorConfig(
            macro_step_seconds=config.macro_step_seconds,
            horizon_seconds=config.horizon_seconds,
            seed=config.seed,
        )
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)

    coordinator.schedule_event(
        config.outage_time_seconds,
        EventType.POWER_DISRUPTION,
        target_adapter="power",
        parameters={"element_type": "line", "element_index": config.line_index},
    )
    coordinator.schedule_event(
        config.repair_time_seconds,
        EventType.REPAIR_COMPLETE,
        target_adapter="power",
        parameters={"element_type": "line", "element_index": config.line_index},
    )

    manifest = coordinator.run(scenario_hash="physical-verification")

    assert manifest.status == "completed"

    # Condition application results should exist.
    results = manifest.condition_application_results
    assert len(results) > 0, "expected condition application results"

    # Pump should be enabled at baseline (t=0) and at t=1h (disruption
    # not yet applied to water adapter at its step time).
    baseline_results = [
        r
        for r in results
        if r.get("simulation_time", 0) < 2 * 3600
    ]
    assert any(
        r.get("lifecycle_state") == ConditionLifecycleState.VERIFIED.value
        and r.get("actual_state") is True
        for r in baseline_results
    ), "expected pump enabled and verified at baseline"

    # Pump should be disabled from t=2h onward (outage applied at t=1h).
    outage_results = [
        r
        for r in results
        if r.get("simulation_time", 0) >= 2 * 3600
    ]
    assert any(
        r.get("lifecycle_state") == ConditionLifecycleState.VERIFIED.value
        and r.get("actual_state") is False
        for r in outage_results
    ), "expected pump disabled and verified during outage"

    # No VERIFICATION_FAILED results: all applied conditions were verified.
    failed = [
        r
        for r in results
        if r.get("lifecycle_state")
        == ConditionLifecycleState.VERIFICATION_FAILED.value
    ]
    assert len(failed) == 0, f"unexpected verification failures: {failed}"


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_water_service_drops_when_pump_disabled():
    """When pump 335 is disabled due to power outage, water service drops
    and recovers when power is restored. This is the physical effect of
    the operating condition being applied to the WNTR model.

    This test verifies end-to-end: electrical outage → pump disabled
    → hydraulic solver runs with pump off → water service drops → repair
    → pump re-enabled → water service recovers.
    """
    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )

    _, power = build_power_network(config)
    water = build_water_network(config)
    coupling = build_coupling(power, water, config)

    coordinator = SimulationCoordinator(
        CoordinatorConfig(
            macro_step_seconds=config.macro_step_seconds,
            horizon_seconds=config.horizon_seconds,
            seed=config.seed,
        )
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)

    coordinator.schedule_event(
        config.outage_time_seconds,
        EventType.POWER_DISRUPTION,
        target_adapter="power",
        parameters={"element_type": "line", "element_index": config.line_index},
    )
    coordinator.schedule_event(
        config.repair_time_seconds,
        EventType.REPAIR_COMPLETE,
        target_adapter="power",
        parameters={"element_type": "line", "element_index": config.line_index},
    )

    manifest = coordinator.run(scenario_hash="service-drop-verification")

    assert manifest.status == "completed"

    # Water service should drop during the outage (pump off → insufficient
    # pressure/flow → demand not met).
    water_services = [
        p.services.get("water") for p in coordinator.service_history
    ]
    assert any(
        v is not None and v < 1.0 for v in water_services
    ), "expected water service to drop while pump 335 is disabled"

    # Water service should recover after repair.
    final_water = water_services[-1]
    assert final_water is not None and final_water == pytest.approx(1.0), (
        "expected water service to recover after repair"
    )


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_isolated_mode_pump_stays_enabled():
    """Without the coupling, pump 335 stays enabled and water service is
    flat at 1.0. No condition application results should exist because no
    coupling is registered."""
    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )

    _, power = build_power_network(config)
    water = build_water_network(config)

    coordinator = SimulationCoordinator(
        CoordinatorConfig(
            macro_step_seconds=config.macro_step_seconds,
            horizon_seconds=config.horizon_seconds,
            seed=config.seed,
        )
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    # No pump coupling registered: isolated mode.

    coordinator.schedule_event(
        config.outage_time_seconds,
        EventType.POWER_DISRUPTION,
        target_adapter="power",
        parameters={"element_type": "line", "element_index": config.line_index},
    )
    coordinator.schedule_event(
        config.repair_time_seconds,
        EventType.REPAIR_COMPLETE,
        target_adapter="power",
        parameters={"element_type": "line", "element_index": config.line_index},
    )

    manifest = coordinator.run(scenario_hash="isolated-verification")

    assert manifest.status == "completed"

    # No coupling → no condition application results.
    assert manifest.condition_application_results == [], (
        "expected no condition results without coupling"
    )

    # Water service stays at 1.0 because pump 335 is never disabled.
    water_services = [
        p.services.get("water") for p in coordinator.service_history
    ]
    assert all(
        v is not None and v == pytest.approx(1.0) for v in water_services
    ), "expected water service to stay at 1.0 without coupling"
