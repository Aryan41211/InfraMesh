"""Solver-backed integration tests for the power->water cascade experiment.

These tests use the real pandapower (IEEE 30-bus) and WNTR (Net3) solvers
with the real coordinator. They verify the end-to-end coupling:

* when the supply line to bus 10 is removed, pump 335 is switched off and
  water service drops;
* when the line is restored, pump 335 is re-enabled and water recovers.

They use a short horizon so they remain fast. They are skipped when
pandapower or WNTR is not installed.
"""

from __future__ import annotations

import pytest

try:  # optional solver dependencies
    import pandapower as pp  # noqa: F401
    import wntr  # noqa: F401
    SOLVERS_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only without solvers
    SOLVERS_AVAILABLE = False

from inframesh.simulation.coordinator import CoordinatorConfig, SimulationCoordinator
from inframesh.simulation.event import EventType

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.fixtures import (
    build_coupling,
    build_power_network,
    build_water_network,
)


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_coupled_run_switches_pump_off_during_outage_and_recovers():
    """A short-horizon coupled run shows the pump off during the outage and
    water service recovered after repair."""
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

    assert power.bus_power_port(config.bus_index) is not None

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

    manifest = coordinator.run(scenario_hash="integration-short")

    assert manifest.status == "completed"
    assert manifest.coupling_evaluations >= 1

    # Power service drops while bus 10 is islanded (outage at hour 1,
    # repair at hour 3; service sampled at end of each macro step).
    power_services = [
        p.services.get("power") for p in coordinator.service_history
    ]
    assert any(v is not None and v < 1.0 for v in power_services), (
        "expected power service to drop during the outage"
    )

    # Water service drops while pump 335 is off and recovers to 1.0 by the
    # end of the horizon (repair at hour 3, service sampled at hour 4).
    water_services = [
        p.services.get("water") for p in coordinator.service_history
    ]
    assert any(v is not None and v < 1.0 for v in water_services), (
        "expected water service to drop while pump 335 is off"
    )
    final_water = water_services[-1]
    assert final_water is not None and final_water == pytest.approx(1.0), (
        "expected water service to recover after repair"
    )

    # Coupling decisions recorded: pump on at baseline, off during outage.
    decisions = coordinator.coupling_evaluations
    assert any(d.enabled for d in decisions), "expected pump on at baseline"
    assert any(not d.enabled for d in decisions), (
        "expected pump off during the outage"
    )


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_isolated_run_water_unaffected_by_power_outage():
    """Without the coupling, pump 335 stays on and water service is flat."""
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

    manifest = coordinator.run(scenario_hash="integration-isolated")

    assert manifest.status == "completed"
    water_services = [
        p.services.get("water") for p in coordinator.service_history
    ]
    # Pump 335 stays on in isolated mode, so water service remains 1.0.
    assert all(
        v is not None and v == pytest.approx(1.0) for v in water_services
    ), "expected water service to stay at 1.0 without coupling"
    # Power still drops during the outage (isolated sectors).
    power_services = [
        p.services.get("power") for p in coordinator.service_history
    ]
    assert any(v is not None and v < 1.0 for v in power_services)


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_bus_power_port_unknown_bus_returns_none():
    """bus_power_port() returns None for a bus index not in the network."""
    config = ExperimentConfig()
    _, power = build_power_network(config)
    assert power.bus_power_port(9999) is None
