"""Compatibility contracts for dependency evaluation.

These tests pin behaviour that must survive the Prompt 4A unification:

* the standalone evaluator intentionally treats an unregistered supplier
  port as zero availability (a conservative, deterministic placeholder);
* the coordinator intentionally fails closed when a required supplier port
  is absent or invalid;
* a legitimately zero supplier port is a different outcome from a missing
  port and is reported as ``PORT_UNAVAILABLE``;
* the standalone evaluator still applies a configured delay immediately but
  records it in the cascade explanation;
* the coordinator defaults an absent restore threshold to full availability
  so a one-sided fail threshold can still recover.
"""

from __future__ import annotations

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus
from inframesh.domain.asset import Asset, AssetDomain, AssetType
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import CouplingStatus, PortDirection, ServicePort
from inframesh.domain.units import KILOWATT

from inframesh.dependencies.evaluator import DependencyEvaluator
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    CoordinatorStatus,
    SimulationCoordinator,
)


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


def _port(name: str, direction: PortDirection) -> ServicePort:
    asset = Asset(
        AssetId(f"asset:{name}"),
        AssetDomain.POWER,
        AssetType.BUS,
        name,
    )
    return ServicePort(
        port_id=PortId.generate(asset.asset_id, name),
        asset_id=asset.asset_id,
        direction=direction,
        service_type="power",
        unit=KILOWATT,
    )


def _dependency(
    supplier: ServicePort,
    consumer: ServicePort,
    *,
    identifier: str = "dep:compat",
    response: DependencyResponse = DependencyResponse.STEP,
    fail_threshold: float | None = 0.5,
    restore_threshold: float | None = 0.5,
    delay_seconds: float = 0.0,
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
        fail_threshold=fail_threshold,
        restore_threshold=restore_threshold,
        delay_seconds=delay_seconds,
    )


def test_standalone_evaluator_missing_supplier_defaults_to_zero() -> None:
    """Historical standalone contract: missing supplier means zero.

    This is intentionally different from the coordinator's fail-closed
    contract and must not be silently changed during unification.
    """
    supplier = _port("supplier", PortDirection.PROVIDES)
    consumer = _port("consumer", PortDirection.CONSUMES)
    evaluator = DependencyEvaluator()
    evaluator.register_port(consumer, 1.0)
    evaluator.add_dependency(_dependency(supplier, consumer))

    result = evaluator.evaluate(trigger_asset_id="asset:supplier")

    assert result.cycles_detected is False
    assert result.port_availabilities[consumer.port_id.value] == 0.0


def test_coordinator_missing_supplier_fails_closed() -> None:
    """Coordinator contract: a missing supplier aborts instead of assuming 1."""
    supplier = _port("supplier", PortDirection.PROVIDES)
    consumer = _port("consumer", PortDirection.CONSUMES)
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=300, macro_step_seconds=300)
    )
    coordinator.register_adapter("power", _MockAdapter([consumer]))
    coordinator.port_availability[consumer.port_id] = 1.0
    coordinator.add_dependency(_dependency(supplier, consumer))

    with pytest.raises(RuntimeError, match="not available"):
        coordinator._evaluate_dependencies()

    assert coordinator.status is CoordinatorStatus.FAILED
    assert any(
        record["status"] == CouplingStatus.SUPPLIER_MISSING.value
        for record in coordinator.coupling_status_records
    )


def test_coordinator_zero_supplier_is_port_unavailable_not_missing() -> None:
    """A zero supplier port is a real availability, not missing data."""
    supplier = _port("supplier", PortDirection.PROVIDES)
    consumer = _port("consumer", PortDirection.CONSUMES)
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=300, macro_step_seconds=300)
    )
    coordinator.register_adapter("power", _MockAdapter([supplier, consumer]))
    coordinator.port_availability[supplier.port_id] = 0.0
    coordinator.port_availability[consumer.port_id] = 1.0
    coordinator.add_dependency(_dependency(supplier, consumer))

    coordinator._evaluate_dependencies()

    assert coordinator.status is not CoordinatorStatus.FAILED
    assert coordinator.port_availability[consumer.port_id] == 0.0
    assert any(
        record["status"] == CouplingStatus.PORT_UNAVAILABLE.value
        for record in coordinator.coupling_status_records
    )
    assert not any(
        record["status"] == CouplingStatus.SUPPLIER_MISSING.value
        for record in coordinator.coupling_status_records
    )


def test_standalone_delay_is_recorded_and_applied_immediately() -> None:
    """Standalone compatibility: the delay is reported, not queued.

    The shared engine owns delay calculation. The standalone evaluator keeps
    its historical immediate application because it has no clock or pending
    change queue; a delayed edge must remain visible in the explanation.
    """
    supplier = _port("supplier", PortDirection.PROVIDES)
    consumer = _port("consumer", PortDirection.CONSUMES)
    evaluator = DependencyEvaluator()
    evaluator.register_port(supplier, 1.0)
    evaluator.register_port(consumer, 1.0)
    evaluator.add_dependency(
        _dependency(
            supplier,
            consumer,
            identifier="dep:delayed",
            response=DependencyResponse.PROPORTIONAL,
            fail_threshold=None,
            restore_threshold=None,
            delay_seconds=300.0,
        )
    )
    evaluator.set_availability(supplier.port_id, 0.25)

    result = evaluator.evaluate(trigger_asset_id="asset:supplier")

    assert result.port_availabilities[consumer.port_id.value] == pytest.approx(
        0.25
    )
    assert len(result.explanation.steps) == 1
    assert result.explanation.steps[0].applied_delay_seconds == 300.0


def test_coordinator_one_sided_fail_threshold_restores_at_full_availability() -> None:
    """A one-sided fail threshold must not trap the consumer in a failed state."""
    supplier = _port("supplier", PortDirection.PROVIDES)
    consumer = _port("consumer", PortDirection.CONSUMES)
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=300, macro_step_seconds=300)
    )
    coordinator.register_adapter("power", _MockAdapter([supplier, consumer]))
    coordinator.port_availability[supplier.port_id] = 1.0
    coordinator.port_availability[consumer.port_id] = 0.0
    coordinator.add_dependency(
        _dependency(
            supplier,
            consumer,
            identifier="dep:fail-only",
            restore_threshold=None,
        )
    )

    coordinator._evaluate_dependencies()

    assert coordinator.port_availability[consumer.port_id] == pytest.approx(1.0)
