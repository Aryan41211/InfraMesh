"""Prompt 4A unification contracts for dependency evaluation.

These tests describe the single dependency semantics shared by the
standalone evaluator and the simulation coordinator:

* response/threshold/hysteresis rules live in one authoritative function;
* DAG order is enough for multi-hop propagation;
* delayed changes are represented once and do not propagate downstream
  before their effective time;
* disabled edges are skipped by both callers.
"""

from __future__ import annotations

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus
from inframesh.domain.asset import Asset, AssetDomain, AssetType
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import PortDirection, ServicePort
from inframesh.domain.units import KILOWATT, Quantity

from inframesh.dependencies import evaluator as dependency_evaluator
from inframesh.dependencies.evaluator import DependencyEvaluator
from inframesh.simulation.coordinator import CoordinatorConfig, SimulationCoordinator


class _MockAdapter:
    """Minimal adapter exposing a fixed set of service ports."""

    def __init__(self, ports: list[ServicePort]) -> None:
        self._last_result = AdapterResult(
            status=AdapterStatus.VALIDATED,
            ports=ports,
        )

    def is_ready(self) -> bool:
        return True

    def last_result(self) -> AdapterResult:
        return self._last_result

    @property
    def solver_name(self) -> str:
        return "mock"

    @property
    def domain(self) -> AssetDomain:
        return AssetDomain.POWER

    def config_hash(self) -> str:
        return "mock-hash"


def _port(name: str) -> ServicePort:
    asset = Asset(
        AssetId(f"asset:{name}"),
        AssetDomain.POWER,
        AssetType.BUS,
        name,
    )
    return ServicePort(
        port_id=PortId(f"port:{name}"),
        asset_id=asset.asset_id,
        direction=PortDirection.PROVIDES,
        service_type="power",
        unit=KILOWATT,
    )


def _dependency(
    identifier: str,
    supplier: ServicePort,
    consumer: ServicePort,
    *,
    response: DependencyResponse = DependencyResponse.PROPORTIONAL,
    delay_seconds: float = 0.0,
    fail_threshold: float | None = None,
    restore_threshold: float | None = None,
    enabled: bool = True,
    nominal_demand: Quantity | None = None,
    capacity: Quantity | None = None,
) -> Dependency:
    return Dependency(
        dependency_id=DependencyId(identifier),
        supplier_asset_id=supplier.asset_id,
        consumer_asset_id=consumer.asset_id,
        supplier_port_id=supplier.port_id,
        consumer_port_id=consumer.port_id,
        service_type="power",
        unit=KILOWATT,
        response_function=response,
        delay_seconds=delay_seconds,
        fail_threshold=fail_threshold,
        restore_threshold=restore_threshold,
        enabled=enabled,
        nominal_demand=nominal_demand,
        capacity=capacity,
    )


def _chain_coordinator(
    delay_seconds: float = 0.0,
) -> tuple[SimulationCoordinator, ServicePort, ServicePort, ServicePort]:
    a, b, c = _port("a"), _port("b"), _port("c")
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=300, macro_step_seconds=300)
    )
    coordinator.register_adapter("power", _MockAdapter([a, b, c]))
    coordinator.add_dependency(
        _dependency("dep:ab", a, b, delay_seconds=delay_seconds)
    )
    coordinator.add_dependency(_dependency("dep:bc", b, c))
    coordinator.run(scenario_hash="unification-chain")
    return coordinator, a, b, c


def test_authoritative_target_function_is_shared() -> None:
    """One function owns response, threshold, and hysteresis semantics."""
    compute_target = dependency_evaluator.compute_dependency_target
    a, b = _port("a"), _port("b")

    proportional = _dependency("dep:prop", a, b)
    assert compute_target(proportional, 0.4, 1.0) == pytest.approx(0.4)

    step = _dependency(
        "dep:step",
        a,
        b,
        response=DependencyResponse.STEP,
        fail_threshold=0.5,
        restore_threshold=0.8,
    )
    assert compute_target(step, 0.3, 1.0) == 0.0
    assert compute_target(step, 0.6, 0.0) == 0.0
    assert compute_target(step, 0.9, 0.0) == 1.0

    linear = _dependency(
        "dep:linear",
        a,
        b,
        response=DependencyResponse.LINEAR,
        nominal_demand=Quantity(50.0, KILOWATT, "instantaneous"),
        capacity=Quantity(100.0, KILOWATT, "instantaneous"),
    )
    assert compute_target(linear, 0.6, 1.0) == pytest.approx(0.3)

    assumed = _dependency(
        "dep:assumed", a, b, response=DependencyResponse.ASSUMED_CUSTOM
    )
    assert compute_target(assumed, 0.0, 0.7) == pytest.approx(0.7)


def test_coordinator_propagates_through_multi_hop_chain() -> None:
    """A -> B -> C propagation uses the same DAG order as the evaluator."""
    coordinator, a, b, c = _chain_coordinator()

    coordinator.port_availability[a.port_id] = 0.25
    coordinator.simulation_time = 300.0
    coordinator._evaluate_dependencies()

    assert coordinator.port_availability[b.port_id] == pytest.approx(0.25)
    assert coordinator.port_availability[c.port_id] == pytest.approx(0.25)
    tail = [
        event.consumer_availability_after
        for event in coordinator.dependency_evaluations[-2:]
    ]
    assert tail == pytest.approx([0.25, 0.25])


def test_delayed_change_does_not_propagate_downstream_early() -> None:
    """A delayed B change must not drive C before it becomes effective."""
    coordinator, a, b, c = _chain_coordinator(delay_seconds=300.0)

    coordinator.port_availability[a.port_id] = 0.25
    coordinator.simulation_time = 0.0
    coordinator._evaluate_dependencies()

    assert coordinator.port_availability[b.port_id] == pytest.approx(1.0)
    assert coordinator.port_availability[c.port_id] == pytest.approx(1.0)
    assert len(coordinator._pending_changes) == 1

    coordinator.simulation_time = 300.0
    coordinator._apply_pending_changes()
    coordinator._evaluate_dependencies()

    assert coordinator.port_availability[b.port_id] == pytest.approx(0.25)
    assert coordinator.port_availability[c.port_id] == pytest.approx(0.25)


def test_repeated_evaluation_does_not_duplicate_pending_changes() -> None:
    """Repeated evaluation at one instant schedules one change per port."""
    coordinator, a, b, _ = _chain_coordinator(delay_seconds=300.0)

    coordinator.port_availability[a.port_id] = 0.25
    coordinator.simulation_time = 0.0
    coordinator._evaluate_dependencies()
    coordinator._evaluate_dependencies()

    assert len(coordinator._pending_changes) == 1
    assert coordinator._pending_changes[0].consumer_port_id == b.port_id


def test_disabled_dependency_is_skipped_by_standalone_evaluator() -> None:
    """Disabled edges are not evaluated by either caller."""
    a, b = _port("a"), _port("b")
    evaluator = DependencyEvaluator()
    evaluator.register_port(a, 1.0)
    evaluator.register_port(b, 1.0)
    evaluator.set_availability(a.port_id, 0.0)
    evaluator.add_dependency(
        _dependency("dep:disabled", a, b, enabled=False)
    )

    result = evaluator.evaluate(trigger_asset_id="asset:a")

    assert result.dependencies_evaluated == 0
    assert result.port_availabilities[b.port_id.value] == pytest.approx(1.0)


def test_disabled_dependency_does_not_create_cycle() -> None:
    """A disabled edge is absent from the evaluation DAG entirely."""
    a, b = _port("a"), _port("b")
    evaluator = DependencyEvaluator()
    evaluator.register_port(a, 0.25)
    evaluator.register_port(b, 1.0)
    evaluator.add_dependency(_dependency("dep:ab", a, b))
    evaluator.add_dependency(_dependency("dep:ba", b, a, enabled=False))

    result = evaluator.evaluate(trigger_asset_id="asset:a")

    assert result.cycles_detected is False
    assert result.dependencies_evaluated == 1
    assert result.port_availabilities[b.port_id.value] == pytest.approx(0.25)
