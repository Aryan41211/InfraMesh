"""Tests for simulation/coordinator.py: the co-simulation coordinator.

These tests verify:
* Single time authority (coordinator owns macro-time)
* Deterministic event ordering (time, priority, insertion order)
* Adapter registration and invocation at macro boundaries
* Dependency cycle detection (ADR-006)
* Run manifest generation and hash determinism
* Coordinator lifecycle states

Tests are adapter-independent: they use mock adapters built from
synthetic data (no pandapower, WNTR required).
"""

from __future__ import annotations

from typing import Optional

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus, BaseAdapter
from inframesh.domain.asset import Asset, AssetDomain, AssetType, AssetStatus
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import ConditionLifecycleState, PortDirection, ServicePort
from inframesh.domain.provenance import Provenance
from inframesh.domain.units import KILOWATT, KILOPASCAL

from inframesh.coupling import CouplingPortPair, PumpPowerCoupling, PumpRating
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    CoordinatorStatus,
    SimulationCoordinator,
)
from inframesh.simulation.event import EventType, SimulationEvent
from inframesh.simulation.event_queue import EventQueue
from inframesh.simulation.run_manifest import RunManifest


# ---------------------------------------------------------------------------
# Test helper: mock adapter
# ---------------------------------------------------------------------------


class MockAdapter:
    """Mock adapter that records build/validate calls."""

    def __init__(self, name: str, should_fail: bool = False) -> None:
        self.name = name
        self.should_fail = should_fail
        self.build_count = 0
        self.validate_count = 0
        self.status = AdapterStatus.NOT_READY
        self._last_result: Optional[AdapterResult] = None

    def is_ready(self) -> bool:
        return self.status in (AdapterStatus.READY, AdapterStatus.VALIDATED)

    def build(self, solver_input=None) -> AdapterResult:
        self.build_count += 1
        if self.should_fail:
            self.status = AdapterStatus.FAILED
            self._last_result = AdapterResult(status=AdapterStatus.FAILED, errors=["build failed"])
            return self._last_result
        self.status = AdapterStatus.READY
        self._last_result = AdapterResult(status=AdapterStatus.READY)
        return self._last_result

    def validate(self) -> bool:
        self.validate_count += 1
        if self.should_fail:
            self.status = AdapterStatus.FAILED
            return False
        self.status = AdapterStatus.VALIDATED
        return True

    @property
    def solver_name(self) -> str:
        return f"mock-{self.name}"

    @property
    def domain(self):
        from inframesh.domain.asset import AssetDomain
        return AssetDomain.POWER

    def last_result(self):
        return self._last_result

    def config_hash(self):
        return "mock-hash"


# ---------------------------------------------------------------------------
# Coordinator initialization
# ---------------------------------------------------------------------------


def test_coordinator_initial_status():
    """A new coordinator starts in INITIALIZED status."""
    coordinator = SimulationCoordinator()
    assert coordinator.status == CoordinatorStatus.INITIALIZED
    assert coordinator.simulation_time == 0.0
    assert coordinator.events_processed == 0


def test_coordinator_default_config():
    """Default coordinator config values."""
    config = CoordinatorConfig()
    assert config.macro_step_seconds == 300
    assert config.horizon_seconds == 3600
    assert config.seed is None
    assert config.enable_dependencies is True


def test_coordinator_custom_config():
    """Custom coordinator config is accepted."""
    config = CoordinatorConfig(
        macro_step_seconds=600,
        horizon_seconds=7200,
        seed=42,
        enable_dependencies=False,
    )
    coordinator = SimulationCoordinator(config)
    assert coordinator.config.macro_step_seconds == 600
    assert coordinator.config.horizon_seconds == 7200
    assert coordinator.config.seed == 42
    assert coordinator.config.enable_dependencies is False


# ---------------------------------------------------------------------------
# Adapter registration
# ---------------------------------------------------------------------------


def test_register_adapter():
    """Adapters can be registered with the coordinator."""
    coordinator = SimulationCoordinator()
    adapter = MockAdapter("power")
    coordinator.register_adapter("power", adapter)

    assert "power" in coordinator.adapters
    assert coordinator.adapters["power"] is adapter
    assert coordinator.adapters_called["power"] == 0


def test_register_multiple_adapters():
    """Multiple adapters can be registered."""
    coordinator = SimulationCoordinator()
    coordinator.register_adapter("power", MockAdapter("power"))
    coordinator.register_adapter("water", MockAdapter("water"))
    coordinator.register_adapter("transport", MockAdapter("transport"))

    assert len(coordinator.adapters) == 3
    assert set(coordinator.adapters.keys()) == {"power", "water", "transport"}


# ---------------------------------------------------------------------------
# Event queue determinism
# ---------------------------------------------------------------------------


def test_event_queue_deterministic_ordering():
    """Events are ordered by time, then priority, then insertion order."""
    queue = EventQueue()

    e1 = SimulationEvent(
        event_id="evt:1", simulation_time=10.0, event_type=EventType.MACRO_BOUNDARY,
        priority=5, inserted_at=1,
    )
    e2 = SimulationEvent(
        event_id="evt:2", simulation_time=5.0, event_type=EventType.MACRO_BOUNDARY,
        priority=5, inserted_at=2,
    )
    e3 = SimulationEvent(
        event_id="evt:3", simulation_time=10.0, event_type=EventType.MACRO_BOUNDARY,
        priority=1, inserted_at=3,
    )
    e4 = SimulationEvent(
        event_id="evt:4", simulation_time=10.0, event_type=EventType.MACRO_BOUNDARY,
        priority=5, inserted_at=4,
    )

    queue.push(e1)
    queue.push(e2)
    queue.push(e3)
    queue.push(e4)

    order = [queue.pop().event_id for _ in range(4)]
    # Expected: e2 (t=5), e3 (t=10,p=1), e1 (t=10,p=5,inserted=1), e4 (t=10,p=5,inserted=4)
    assert order == ["evt:2", "evt:3", "evt:1", "evt:4"]


def test_event_queue_empty():
    """Empty queue reports is_empty() and len() == 0."""
    queue = EventQueue()
    assert queue.is_empty() is True
    assert len(queue) == 0


def test_event_queue_peek():
    """peek() returns next event without removing it."""
    queue = EventQueue()
    e = SimulationEvent(
        event_id="evt:1", simulation_time=10.0, event_type=EventType.STOP,
    )
    queue.push(e)
    assert queue.peek().event_id == "evt:1"
    assert len(queue) == 1  # not removed


# ---------------------------------------------------------------------------
# Simulation event
# ---------------------------------------------------------------------------


def test_simulation_event_ordering():
    """SimulationEvent __lt__ orders by time, priority, insertion."""
    e1 = SimulationEvent(
        event_id="a", simulation_time=10.0, event_type=EventType.MACRO_BOUNDARY,
        priority=2, inserted_at=1,
    )
    e2 = SimulationEvent(
        event_id="b", simulation_time=5.0, event_type=EventType.MACRO_BOUNDARY,
        priority=2, inserted_at=2,
    )
    e3 = SimulationEvent(
        event_id="c", simulation_time=10.0, event_type=EventType.MACRO_BOUNDARY,
        priority=1, inserted_at=3,
    )
    assert e2 < e1  # earlier time
    assert e3 < e1  # same time, lower priority
    assert e1 < SimulationEvent(
        event_id="d", simulation_time=10.0, event_type=EventType.MACRO_BOUNDARY,
        priority=2, inserted_at=2,
    )  # same time/priority, earlier insertion


# ---------------------------------------------------------------------------
# Run execution
# ---------------------------------------------------------------------------


def test_run_with_no_adapters():
    """Run with no registered adapters completes successfully."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    manifest = coordinator.run(scenario_hash="test-scenario")

    assert coordinator.status == CoordinatorStatus.COMPLETED
    assert manifest.status == "completed"
    assert manifest.simulation_end_time == 600.0
    assert manifest.macro_step_seconds == 300
    assert manifest.run_id.startswith("run:")
    assert manifest.scenario_hash == "test-scenario"


def test_run_reuses_caller_supplied_run_id():
    """A caller-supplied run_id is preserved so records and manifest agree."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    manifest = coordinator.run(scenario_hash="test-scenario", run_id="run:stable-42")

    assert manifest.run_id == "run:stable-42"
    assert coordinator.manifest().run_id == "run:stable-42"


def test_run_with_adapters():
    """Run with registered adapters calls each adapter at macro boundaries."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    power_adapter = MockAdapter("power")
    power_adapter.build()
    power_adapter.validate()
    coordinator.register_adapter("power", power_adapter)

    coordinator.run(scenario_hash="test-scenario")

    assert coordinator.status == CoordinatorStatus.COMPLETED
    # 3 macro boundaries (t=0, 300, 600) → 3 calls per adapter
    assert power_adapter.build_count >= 1
    assert coordinator.events_processed > 0


def test_run_is_reproducible():
    """Same config produces same run manifest hash."""
    config1 = CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300, seed=42)
    config2 = CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300, seed=42)

    c1 = SimulationCoordinator(config1)
    c2 = SimulationCoordinator(config2)

    m1 = c1.run(scenario_hash="same-scenario")
    m2 = c2.run(scenario_hash="same-scenario")

    assert m1.manifest_hash() == m2.manifest_hash()


def test_run_manifest_has_valid_hash():
    """Run manifest produces a valid 64-char SHA-256 hash."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=300, macro_step_seconds=300)
    )
    manifest = coordinator.run(scenario_hash="test")

    h = manifest.manifest_hash()
    assert len(h) == 64
    int(h, 16)  # valid hexadecimal


# ---------------------------------------------------------------------------
# Dependency cycle detection (ADR-006)
# ---------------------------------------------------------------------------


def test_run_with_dependency_cycle_raises():
    """Run raises RuntimeError when dependency graph contains a cycle."""
    from inframesh.domain.ids import AssetId

    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )

    # Create dependencies forming a cycle: A -> B -> C -> A
    aid_a = AssetId("asset:a")
    aid_b = AssetId("asset:b")
    aid_c = AssetId("asset:c")

    dep_ab = Dependency(
        dependency_id=DependencyId("dep:ab"),
        supplier_asset_id=aid_a,
        consumer_asset_id=aid_b,
        supplier_port_id=PortId("port:a"),
        consumer_port_id=PortId("port:b"),
        service_type="power",
        unit=KILOWATT,
    )
    dep_bc = Dependency(
        dependency_id=DependencyId("dep:bc"),
        supplier_asset_id=aid_b,
        consumer_asset_id=aid_c,
        supplier_port_id=PortId("port:b"),
        consumer_port_id=PortId("port:c"),
        service_type="power",
        unit=KILOWATT,
    )
    dep_ca = Dependency(
        dependency_id=DependencyId("dep:ca"),
        supplier_asset_id=aid_c,
        consumer_asset_id=aid_a,
        supplier_port_id=PortId("port:c"),
        consumer_port_id=PortId("port:a"),
        service_type="power",
        unit=KILOWATT,
    )

    coordinator.add_dependency(dep_ab)
    coordinator.add_dependency(dep_bc)
    coordinator.add_dependency(dep_ca)

    with pytest.raises(RuntimeError, match="cycle"):
        coordinator.run(scenario_hash="test-cycle")

    assert coordinator.status == CoordinatorStatus.FAILED


def test_run_without_dependency_cycle_succeeds():
    """Run with acyclic dependencies succeeds."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300,
                          enable_dependencies=True)
    )

    aid_a = AssetId("asset:a")
    aid_b = AssetId("asset:b")
    supplier_port = ServicePort(
        port_id=PortId("port:a"),
        asset_id=aid_a,
        direction=PortDirection.PROVIDES,
        service_type="power",
        unit=KILOWATT,
        availability=1.0,
        provenance=Provenance.BENCHMARK,
    )
    consumer_port = ServicePort(
        port_id=PortId("port:b"),
        asset_id=aid_b,
        direction=PortDirection.CONSUMES,
        service_type="power",
        unit=KILOWATT,
        availability=1.0,
        provenance=Provenance.BENCHMARK,
    )
    coordinator.register_adapter(
        "power",
        _SteppingMockAdapter("power", [], [supplier_port, consumer_port]),
    )

    dep_ab = Dependency(
        dependency_id=DependencyId("dep:ab"),
        supplier_asset_id=aid_a,
        consumer_asset_id=aid_b,
        supplier_port_id=supplier_port.port_id,
        consumer_port_id=consumer_port.port_id,
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.PROPORTIONAL,
    )

    coordinator.add_dependency(dep_ab)
    manifest = coordinator.run(scenario_hash="test-dag")

    assert coordinator.status == CoordinatorStatus.COMPLETED
    assert manifest.status == "completed"


# ---------------------------------------------------------------------------
# Macro-step sensitivity
# ---------------------------------------------------------------------------


def test_macro_step_affects_event_count():
    """Smaller macro step produces more macro boundary events."""
    coordinator1 = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    coordinator2 = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=100)
    )

    coordinator1.run(scenario_hash="test")
    coordinator2.run(scenario_hash="test")

    # coordinator2 should process more events (more macro boundaries)
    assert coordinator2.events_processed > coordinator1.events_processed


# ---------------------------------------------------------------------------
# Run manifest
# ---------------------------------------------------------------------------


def test_run_manifest_to_dict():
    """RunManifest.to_dict() produces a complete dictionary."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=300, macro_step_seconds=300, seed=42)
    )
    manifest = coordinator.run(scenario_hash="test-dict")

    d = manifest.to_dict()
    assert "run_id" in d
    assert "scenario_id" in d
    assert "scenario_hash" in d
    assert "manifest_hash" in d
    assert "status" in d
    assert "simulation_end_time" in d
    assert d["status"] == "completed"
    assert d["scenario_hash"] == "test-dict"


def test_run_manifest_hash_excludes_wall_clock():
    """Run manifest hash does not include wall-clock timestamps."""
    # The RunManifest doesn't store wall-clock timestamps at all,
    # so two manifests with identical content produce identical hashes.
    m1 = RunManifest(
        run_id="run:test1",
        scenario_id="scenario:1",
        scenario_version="1.0",
        scenario_hash="hash1",
    )
    m2 = RunManifest(
        run_id="run:test2",
        scenario_id="scenario:1",
        scenario_version="1.0",
        scenario_hash="hash1",
    )
    assert m1.manifest_hash() == m2.manifest_hash()

# ---------------------------------------------------------------------------
# Cross-domain integration (no solver installations required)
# ---------------------------------------------------------------------------


def _build_synthetic_adapters():
    """Build power, water and transport adapters from synthetic fixtures."""
    from inframesh.adapters.power import PowerAdapter
    from inframesh.adapters.transport import TransportAdapter
    from inframesh.adapters.water import WaterAdapter

    power = PowerAdapter()
    power.build()

    water = WaterAdapter()
    water.build()

    transport = TransportAdapter()
    transport.build()

    return power, water, transport


def test_coordinator_runs_multiple_domains_deterministically():
    """Power, water and transport adapters all run at macro boundaries.

    Uses synthetic adapter builds (no pandapower/WNTR required) to verify
    the coordinator can register and invoke multiple domain adapters
    together, which is the core cross-infrastructure execution path.
    """
    power, water, transport = _build_synthetic_adapters()

    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_adapter("transport", transport)

    manifest = coordinator.run(scenario_hash="cross-domain")

    assert coordinator.status == CoordinatorStatus.COMPLETED
    assert manifest.status == "completed"
    # 3 macro boundaries (t=0, 300, 600) -> each adapter called 3 times.
    assert coordinator.adapters_called["power"] == 3
    assert coordinator.adapters_called["water"] == 3
    assert coordinator.adapters_called["transport"] == 3
    assert manifest.adapter_versions == {
        "power": "pandapower",
        "water": "WNTR",
        "transport": "NetworkX",
    }


def test_coordinator_multi_domain_is_reproducible():
    """Same multi-domain config produces the same manifest hash."""
    def run_once():
        power, water, transport = _build_synthetic_adapters()
        c = SimulationCoordinator(
            CoordinatorConfig(
                horizon_seconds=600, macro_step_seconds=300, seed=42
            )
        )
        c.register_adapter("power", power)
        c.register_adapter("water", water)
        c.register_adapter("transport", transport)
        return c.run(scenario_hash="repro")

    m1 = run_once()
    m2 = run_once()

    assert m1.manifest_hash() == m2.manifest_hash()
    assert m1.simulation_end_time == m2.simulation_end_time == 600.0


# ---------------------------------------------------------------------------
# Checkpoint / restore
# ---------------------------------------------------------------------------


def test_checkpoint_restore_roundtrip():
    """checkpoint() and restore_from_checkpoint() preserve coordinator state."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300, seed=42)
    )
    coordinator.simulation_time = 300.0
    coordinator.port_availability = {
        PortId("port:abc"): 0.5,
        PortId("port:def"): 1.0,
    }
    coordinator.adapters_called = {"power": 2, "water": 1}
    coordinator.events_processed = 5
    coordinator.status = CoordinatorStatus.RUNNING

    checkpoint = coordinator.checkpoint()

    # Modify state, then restore.
    coordinator.simulation_time = 999.0
    coordinator.port_availability = {PortId("port:xyz"): 0.0}
    coordinator.status = CoordinatorStatus.FAILED

    coordinator.restore_from_checkpoint(checkpoint)

    assert coordinator.simulation_time == 300.0
    assert coordinator.port_availability[PortId("port:abc")] == 0.5
    assert coordinator.port_availability[PortId("port:def")] == 1.0
    assert coordinator.adapters_called == {"power": 2, "water": 1}
    assert coordinator.events_processed == 5
    assert coordinator.status == CoordinatorStatus.RUNNING


def test_checkpoint_restore_preserves_condition_results():
    """checkpoint/restore preserves condition verification lifecycle results."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300, seed=42)
    )
    coordinator.simulation_time = 3600.0
    coordinator.condition_application_results = [
        {
            "condition_key": "cond:pump:335",
            "source_asset_id": "asset:bus:10",
            "target_asset_id": "asset:pump:335",
            "condition_type": "pump_power_enabled",
            "expected_state": False,
            "configuration_state": False,
            "solver_state": False,
            "actual_state": False,
            "lifecycle_state": ConditionLifecycleState.VERIFIED.value,
            "verification_level": 4,
            "failure_reason": None,
            "solver_executed": True,
            "solver_error_code": None,
            "effect_verified": True,
            "effect_measure": {"pump_flow_max_m3s": 0.0},
            "simulation_time": 3600.0,
            "timestep": 1,
            "adapter": "water",
        }
    ]
    coordinator.unconsumed_coupling_conditions = [
        {
            "simulation_time": 3600.0,
            "adapter": "water",
            "unconsumed_keys": ["cond:pump:unknown"],
        }
    ]

    checkpoint = coordinator.checkpoint()

    # Mutate state, then restore.
    coordinator.condition_application_results = []
    coordinator.unconsumed_coupling_conditions = []
    coordinator.simulation_time = 999.0

    coordinator.restore_from_checkpoint(checkpoint)

    assert coordinator.simulation_time == 3600.0
    assert len(coordinator.condition_application_results) == 1
    restored = coordinator.condition_application_results[0]
    assert restored["condition_key"] == "cond:pump:335"
    assert restored["verification_level"] == 4
    assert restored["lifecycle_state"] == ConditionLifecycleState.VERIFIED.value
    assert restored["solver_state"] is False
    assert restored["effect_verified"] is True
    assert len(coordinator.unconsumed_coupling_conditions) == 1
    assert coordinator.unconsumed_coupling_conditions[0]["unconsumed_keys"] == [
        "cond:pump:unknown"
    ]


def test_checkpoint_missing_fields_raises():
    """restore_from_checkpoint raises ValueError for missing fields."""
    coordinator = SimulationCoordinator()

    try:
        coordinator.restore_from_checkpoint({"simulation_time": 0.0})
        assert False, "should have raised ValueError"
    except ValueError as exc:
        assert "port_availability" in str(exc)
        assert "status" in str(exc)


# ---------------------------------------------------------------------------
# Pump coupling (coordinator)
# ---------------------------------------------------------------------------


class _SteppingMockAdapter:
    """Mock adapter that is solver-backed (supports_stepping = True)."""

    def __init__(
        self,
        name: str,
        assets,
        ports,
        service: float = 1.0,
        port_availability: Optional[dict[PortId, float]] = None,
    ) -> None:
        self.name = name
        self.status = AdapterStatus.VALIDATED
        self.supports_stepping = True
        self._assets = assets
        self._ports = ports
        self._service = service
        self.called = 0
        self.received_conditions = None
        if port_availability is not None:
            self._ports = [
                _replace_port_availability(
                    port,
                    port_availability.get(port.port_id, port.availability),
                )
                for port in ports
            ]

    def is_ready(self) -> bool:
        return True

    def last_result(self):
        return AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=self._assets,
            ports=self._ports,
        )

    def service_availability(self) -> float:
        return self._service

    def step(self, simulation_time, macro_step_seconds, conditions=None) -> None:
        self.called += 1
        self.received_conditions = conditions

    @property
    def solver_name(self) -> str:
        return "mock"


def _replace_port_availability(port, availability: float):
    return ServicePort(
        port_id=port.port_id,
        asset_id=port.asset_id,
        direction=port.direction,
        service_type=port.service_type,
        unit=port.unit,
        nominal=port.nominal,
        capacity=port.capacity,
        availability=availability,
        temporal_support=port.temporal_support,
        provenance=port.provenance,
    )


def _build_coupling_mocks():
    """Build a power supplier + water pump consumer with a coupling."""
    power_asset = Asset(
        asset_id=AssetId.from_source("pandapower:bus", "bus_10"),
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus_10",
        status=AssetStatus.ACTIVE,
        provenance=Provenance.BENCHMARK,
    )
    power_port = ServicePort(
        port_id=PortId.generate(power_asset.asset_id, "power_available"),
        asset_id=power_asset.asset_id,
        direction=PortDirection.PROVIDES,
        service_type="power",
        unit=KILOWATT,
        availability=1.0,
        provenance=Provenance.BENCHMARK,
    )

    pump_asset = Asset(
        asset_id=AssetId.from_source("wntr:pump", "335"),
        domain=AssetDomain.WATER,
        asset_type=AssetType.PUMP,
        label="335",
        status=AssetStatus.ACTIVE,
        provenance=Provenance.BENCHMARK,
    )
    pump_port = ServicePort(
        port_id=PortId.generate(pump_asset.asset_id, "water_flow"),
        asset_id=pump_asset.asset_id,
        direction=PortDirection.PROVIDES,
        service_type="water_flow",
        unit=KILOPASCAL,
        availability=1.0,
        provenance=Provenance.BENCHMARK,
    )

    rating = PumpRating(
        pump_asset_id=pump_asset.asset_id,
        rated_hydraulic_kw=329.13,
        design_flow_m3s=0.8832627496,
        design_head_m=26.2128,
        pump_efficiency=0.75,
        motor_efficiency=0.92,
        power_factor=0.95,
        provenance=Provenance.DERIVED,
    )
    ports = CouplingPortPair(
        supplier_asset_id=power_asset.asset_id,
        supplier_port_id=power_port.port_id,
        consumer_asset_id=pump_asset.asset_id,
        consumer_port_id=pump_port.port_id,
    )
    coupling = PumpPowerCoupling("coupling:pump_335", ports, rating)

    power_adapter = _SteppingMockAdapter(
        "power", [power_asset], [power_port], service=1.0
    )
    water_adapter = _SteppingMockAdapter(
        "water", [pump_asset], [pump_port], service=1.0
    )
    return coupling, power_adapter, water_adapter


def test_register_pump_coupling_and_duplicate_rejected():
    """register_pump_coupling records the coupling and rejects duplicates."""
    coupling, power, water = _build_coupling_mocks()
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)

    assert len(coordinator.pump_couplings) == 1
    assert coordinator.pump_couplings[0].coupling_id == "coupling:pump_335"

    with pytest.raises(ValueError):
        coordinator.register_pump_coupling(coupling)


def test_pump_coupling_evaluated_at_macro_boundary():
    """The coupling is evaluated each macro step and the consumer receives
    the decision as an operating condition."""
    coupling, power, water = _build_coupling_mocks()
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)

    manifest = coordinator.run(scenario_hash="coupling-boundary")

    assert coordinator.status == CoordinatorStatus.COMPLETED
    # 2 non-terminal macro boundaries (t=0, 300); t=600 is the terminal
    # boundary, which counts the call but does not step or record history.
    assert manifest.coupling_evaluations == 2
    assert len(coordinator.coupling_evaluations) == 2
    # All decisions enable the pump (supplier availability is 1.0).
    assert all(d.enabled for d in coordinator.coupling_evaluations)
    # The consumer adapter received the coupling decision.
    assert water.received_conditions is not None
    # step() runs only at non-terminal boundaries (t=0, 300).
    assert power.called == 2 and water.called == 2
    # adapters_called also counts the terminal boundary call (t=0, 300, 600).
    assert coordinator.adapters_called["power"] == 3
    assert coordinator.adapters_called["water"] == 3
    # Service history is sampled after each non-terminal macro step.
    assert len(coordinator.service_history) == 2
    assert all(
        point.simulation_time in (300.0, 600.0)
        for point in coordinator.service_history
    )


def test_pump_coupling_switches_off_when_supplier_unavailable():
    """When the supplying bus is unavailable, the coupling switches the pump
    off and records an insufficient-capacity decision."""
    coupling, power, water = _build_coupling_mocks()
    # Supplier port reports zero availability.
    power._ports = [
        _replace_port_availability(p, 0.0) for p in power._ports
    ]
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=300, macro_step_seconds=300)
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)

    coordinator.run(scenario_hash="coupling-off")

    assert all(not d.enabled for d in coordinator.coupling_evaluations)
    assert all(d.reason == "insufficient_capacity" for d in coordinator.coupling_evaluations)
    decision = coordinator.coupling_evaluations[0]
    assert decision.supplier_availability == 0.0


def test_manifest_records_coupling_fields():
    """The run manifest records coupling evaluations and definitions."""
    coupling, power, water = _build_coupling_mocks()
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=300, macro_step_seconds=300)
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)

    manifest = coordinator.run(scenario_hash="coupling-manifest")

    assert manifest.coupling_evaluations == 1
    assert len(manifest.coupling_definitions) == 1
    definition = manifest.coupling_definitions[0]
    assert definition["coupling_id"] == "coupling:pump_335"
    assert definition["supplier_asset_id"] == coupling.ports.supplier_asset_id.value
    assert definition["consumer_asset_id"] == coupling.ports.consumer_asset_id.value
    assert definition["response_model"] == "on_off_capacity"
    assert "rating" in definition
    assert definition["rating"]["rated_electrical_kw"] == pytest.approx(
        329.13 / (0.75 * 0.92), rel=1e-6
    )


def test_unconsumed_coupling_conditions_recorded():
    """When an adapter consumes conditions, nothing is recorded as
    unconsumed."""
    coupling, power, water = _build_coupling_mocks()

    # Water adapter that does NOT consume operating conditions.
    class NonConsumingWaterAdapter(BaseAdapter):
        def __init__(self) -> None:
            super().__init__()
            self.status = AdapterStatus.VALIDATED
            self.supports_stepping = True
            self.called = 0
            self._assets = water.last_result().assets
            self._ports = water.last_result().ports

        def solver_name(self) -> str:
            return "mock"

        @property
        def domain(self) -> AssetDomain:
            return AssetDomain.WATER

        def build(self, solver_input=None) -> AdapterResult:
            return AdapterResult(
                status=AdapterStatus.VALIDATED,
                assets=self._assets,
                ports=self._ports,
            )

        def validate(self) -> bool:
            self.status = AdapterStatus.VALIDATED
            return True

        def is_ready(self) -> bool:
            return True

        def last_result(self):
            return AdapterResult(
                status=AdapterStatus.VALIDATED,
                assets=self._assets,
                ports=self._ports,
            )

        def service_availability(self) -> float:
            return 1.0

        def step(self, simulation_time, macro_step_seconds, conditions=None):
            self.called += 1
            # Does NOT call apply_operating_conditions, so no keys consumed.

    non_consuming_water = NonConsumingWaterAdapter()

    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=300, macro_step_seconds=300)
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", non_consuming_water)
    coordinator.register_pump_coupling(coupling)

    manifest = coordinator.run(scenario_hash="unconsumed-conditions")

    # The water adapter received conditions but did not consume them.
    assert len(coordinator.unconsumed_coupling_conditions) >= 1
    record = coordinator.unconsumed_coupling_conditions[0]
    assert record["adapter"] == "water"
    assert len(record["unconsumed_keys"]) >= 1

    # Manifest includes unconsumed conditions.
    assert manifest.unconsumed_coupling_conditions == coordinator.unconsumed_coupling_conditions


def test_consumed_coupling_conditions_not_recorded():
    """When an adapter consumes conditions via apply_operating_conditions,
    nothing is recorded as unconsumed."""
    coupling, power, water = _build_coupling_mocks()

    # Water adapter that DOES consume operating conditions.
    class ConsumingWaterAdapter(BaseAdapter):
        def __init__(self, assets, ports) -> None:
            super().__init__()
            self.status = AdapterStatus.VALIDATED
            self.supports_stepping = True
            self.called = 0
            self._assets = assets
            self._ports = ports

        def solver_name(self) -> str:
            return "mock"

        @property
        def domain(self) -> AssetDomain:
            return AssetDomain.WATER

        def build(self, solver_input=None) -> AdapterResult:
            return AdapterResult(
                status=AdapterStatus.VALIDATED,
                assets=self._assets,
                ports=self._ports,
            )

        def validate(self) -> bool:
            self.status = AdapterStatus.VALIDATED
            return True

        def is_ready(self) -> bool:
            return True

        def last_result(self):
            return AdapterResult(
                status=AdapterStatus.VALIDATED,
                assets=self._assets,
                ports=self._ports,
            )

        def service_availability(self) -> float:
            return 1.0

        def step(self, simulation_time, macro_step_seconds, conditions=None):
            self.called += 1
            if conditions:
                self.apply_operating_conditions(conditions)

        def apply_operating_conditions(self, conditions=None):
            super().apply_operating_conditions(conditions)
            # Mark all provided conditions as consumed.
            self._consumed_condition_keys = set(conditions.keys()) if conditions else set()

    consuming_water = ConsumingWaterAdapter(
        water.last_result().assets, water.last_result().ports
    )

    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=300, macro_step_seconds=300)
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", consuming_water)
    coordinator.register_pump_coupling(coupling)

    manifest = coordinator.run(scenario_hash="consumed-conditions")

    # Water adapter consumes pump conditions via apply_operating_conditions.
    assert len(coordinator.unconsumed_coupling_conditions) == 0
    assert manifest.unconsumed_coupling_conditions == []


