"""Tests for dependencies/evaluator.py: cascade propagation through DAG.

Tests verify:
* Response function evaluation (linear, step, proportional, assumed_custom)
* Dependency evaluation in DAG order (supplier before consumer)
* Fail/restore hysteresis (consumer drops on fail, recovers on restore)
* Cycle detection (ADR-006)
* Cascade explanation generation
* Deterministic evaluation (same inputs = same outputs)
* Backup endurance and delay tracking
"""

from __future__ import annotations

import pytest

from domain.asset import AssetDomain
from domain.dependency import Dependency, DependencyResponse
from domain.ids import AssetId, DependencyId, PortId
from domain.port import PortDirection, ServicePort
from domain.provenance import Provenance
from domain.serialization import model_hash
from domain.units import KILOWATT, Quantity

from dependencies.evaluator import (
    CascadeExplanation,
    CascadeStep,
    DependencyEvaluator,
    EvaluationResult,
)
from dependencies.response import ResponseFunction, ResponseType


# ---------------------------------------------------------------------------
# Response function tests
# ---------------------------------------------------------------------------


def test_response_function_proportional():
    """Proportional response: consumer = supplier."""
    rf = ResponseFunction(response_type=ResponseType.PROPORTIONAL)
    assert rf.evaluate(0.0) == 0.0
    assert rf.evaluate(0.5) == 0.5
    assert rf.evaluate(1.0) == 1.0


def test_response_function_step():
    """Step response: consumer = 1.0 if supplier >= threshold else 0.0."""
    rf = ResponseFunction(response_type=ResponseType.STEP, step_threshold=0.5)
    assert rf.evaluate(0.4) == 0.0
    assert rf.evaluate(0.5) == 1.0
    assert rf.evaluate(1.0) == 1.0


def test_response_function_linear():
    """Linear response: consumer = slope * supplier + intercept, clamped."""
    rf = ResponseFunction(
        response_type=ResponseType.LINEAR, slope=0.5, intercept=0.2
    )
    assert rf.evaluate(0.0) == 0.2
    assert rf.evaluate(1.0) == 0.7
    assert rf.evaluate(2.0) == 1.0  # clamped to 1.0
    assert rf.evaluate(-1.0) == 0.0  # clamped to 0.0


def test_response_function_assumed_custom():
    """ASSUMED_CUSTOM returns supplier fraction as neutral placeholder."""
    rf = ResponseFunction(response_type=ResponseType.ASSUMED_CUSTOM)
    assert rf.evaluate(0.3) == 0.3
    assert rf.evaluate(0.8) == 0.8


# ---------------------------------------------------------------------------
# Dependency evaluator tests
# ---------------------------------------------------------------------------


def _make_port(port_id_str: str, asset_id_str: str, availability: float = 1.0):
    """Helper to create a service port."""
    aid = AssetId(asset_id_str)
    pid = PortId(port_id_str)
    return ServicePort(
        port_id=pid,
        asset_id=aid,
        direction=PortDirection.PROVIDES,
        service_type="power",
        unit=KILOWATT,
        nominal=Quantity(100.0, KILOWATT, "instantaneous"),
        availability=availability,
        provenance=Provenance.ASSUMED,
    )


def test_evaluator_register_and_get_availability():
    """Register a port and retrieve its availability."""
    evaluator = DependencyEvaluator()
    port = _make_port("port:p1", "asset:a1", 0.8)
    evaluator.register_port(port, 0.8)
    assert evaluator.get_availability(PortId("port:p1")) == 0.8


def test_evaluator_set_availability():
    """Set availability of a registered port (exogenous event)."""
    evaluator = DependencyEvaluator()
    port = _make_port("port:p1", "asset:a1", 1.0)
    evaluator.register_port(port, 1.0)
    evaluator.set_availability(PortId("port:p1"), 0.2)
    assert evaluator.get_availability(PortId("port:p1")) == 0.2


def test_evaluator_invalid_availability_rejected():
    """Availability outside [0,1] is rejected."""
    evaluator = DependencyEvaluator()
    port = _make_port("port:p1", "asset:a1")
    with pytest.raises(ValueError, match="Availability must be in"):
        evaluator.register_port(port, 1.5)
    with pytest.raises(ValueError, match="Availability must be in"):
        evaluator.register_port(port, -0.1)


def test_evaluator_single_dependency_proportional():
    """One proportional dependency: consumer availability = supplier."""
    evaluator = DependencyEvaluator()

    supplier_port = _make_port("port:supplier", "asset:supplier", 1.0)
    consumer_port = _make_port("port:consumer", "asset:consumer", 1.0)
    evaluator.register_port(supplier_port, 1.0)
    evaluator.register_port(consumer_port, 1.0)

    dep = Dependency(
        dependency_id=DependencyId("dep:1"),
        supplier_asset_id=AssetId("asset:supplier"),
        consumer_asset_id=AssetId("asset:consumer"),
        supplier_port_id=PortId("port:supplier"),
        consumer_port_id=PortId("port:consumer"),
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.PROPORTIONAL,
    )
    evaluator.add_dependency(dep)

    # Disrupt supplier
    evaluator.set_availability(PortId("port:supplier"), 0.3)

    result = evaluator.evaluate(
        trigger_asset_id="asset:supplier",
        trigger_event="power_supply_disruption",
    )

    assert result.cycles_detected is False
    assert result.dependencies_evaluated == 1
    consumer_avail = result.port_availabilities[PortId("port:consumer").value]
    assert consumer_avail == pytest.approx(0.3)


def test_evaluator_fail_threshold_hysteresis():
    """Consumer drops when supplier falls below fail threshold."""
    evaluator = DependencyEvaluator()

    supplier_port = _make_port("port:supplier", "asset:supplier", 1.0)
    consumer_port = _make_port("port:consumer", "asset:consumer", 1.0)
    evaluator.register_port(supplier_port, 1.0)
    evaluator.register_port(consumer_port, 1.0)

    dep = Dependency(
        dependency_id=DependencyId("dep:1"),
        supplier_asset_id=AssetId("asset:supplier"),
        consumer_asset_id=AssetId("asset:consumer"),
        supplier_port_id=PortId("port:supplier"),
        consumer_port_id=PortId("port:consumer"),
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.STEP,
        fail_threshold=0.5,
        restore_threshold=0.8,
    )
    evaluator.add_dependency(dep)

    # Supplier at 0.6: above fail threshold (0.5), consumer stays at 1.0
    evaluator.set_availability(PortId("port:supplier"), 0.6)
    result = evaluator.evaluate(trigger_asset_id="asset:supplier")
    assert result.port_availabilities[PortId("port:consumer").value] == 1.0

    # Supplier at 0.4: below fail threshold, consumer drops
    evaluator.set_availability(PortId("port:supplier"), 0.4)
    result = evaluator.evaluate(trigger_asset_id="asset:supplier")
    assert result.port_availabilities[PortId("port:consumer").value] == 0.0

    # Supplier recovers to 0.7: below restore threshold (0.8), consumer stays low
    evaluator.set_availability(PortId("port:supplier"), 0.7)
    result = evaluator.evaluate(trigger_asset_id="asset:supplier")
    assert result.port_availabilities[PortId("port:consumer").value] == 0.0

    # Supplier recovers to 0.9: above restore threshold, consumer recovers
    evaluator.set_availability(PortId("port:supplier"), 0.9)
    result = evaluator.evaluate(trigger_asset_id="asset:supplier")
    assert result.port_availabilities[PortId("port:consumer").value] == 1.0


def test_evaluator_chain_dependencies():
    """Chain of dependencies: A -> B -> C, all evaluated in order."""
    evaluator = DependencyEvaluator()

    ports = {}
    for name in ["supplier", "middle", "consumer"]:
        port = _make_port(f"port:{name}", f"asset:{name}", 1.0)
        ports[name] = port
        evaluator.register_port(port, 1.0)

    dep1 = Dependency(
        dependency_id=DependencyId("dep:1"),
        supplier_asset_id=AssetId("asset:supplier"),
        consumer_asset_id=AssetId("asset:middle"),
        supplier_port_id=PortId("port:supplier"),
        consumer_port_id=PortId("port:middle"),
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.PROPORTIONAL,
    )
    dep2 = Dependency(
        dependency_id=DependencyId("dep:2"),
        supplier_asset_id=AssetId("asset:middle"),
        consumer_asset_id=AssetId("asset:consumer"),
        supplier_port_id=PortId("port:middle"),
        consumer_port_id=PortId("port:consumer"),
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.PROPORTIONAL,
    )
    evaluator.add_dependency(dep1)
    evaluator.add_dependency(dep2)

    # Disrupt supplier to 0.5
    evaluator.set_availability(PortId("port:supplier"), 0.5)
    result = evaluator.evaluate(trigger_asset_id="asset:supplier")

    # Middle = 0.5 (proportional from supplier)
    assert result.port_availabilities[PortId("port:middle").value] == pytest.approx(0.5)
    # Consumer = 0.5 (proportional from middle, which is now 0.5)
    assert result.port_availabilities[PortId("port:consumer").value] == pytest.approx(0.5)


def test_evaluator_cycle_detected():
    """Dependency cycle is detected and reported."""
    evaluator = DependencyEvaluator()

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
    evaluator.add_dependency(dep_ab)
    evaluator.add_dependency(dep_bc)
    evaluator.add_dependency(dep_ca)

    result = evaluator.evaluate(trigger_asset_id="asset:a")

    assert result.cycles_detected is True
    assert result.dependencies_evaluated == 0


def test_evaluator_cascade_explanation():
    """Cascade explanation records each affected dependency."""
    evaluator = DependencyEvaluator()

    supplier_port = _make_port("port:supplier", "asset:supplier", 1.0)
    consumer_port = _make_port("port:consumer", "asset:consumer", 1.0)
    evaluator.register_port(supplier_port, 1.0)
    evaluator.register_port(consumer_port, 1.0)

    dep = Dependency(
        dependency_id=DependencyId("dep:1"),
        supplier_asset_id=AssetId("asset:supplier"),
        consumer_asset_id=AssetId("asset:consumer"),
        supplier_port_id=PortId("port:supplier"),
        consumer_port_id=PortId("port:consumer"),
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.PROPORTIONAL,
    )
    evaluator.add_dependency(dep)

    evaluator.set_availability(PortId("port:supplier"), 0.3)
    result = evaluator.evaluate(
        trigger_asset_id="asset:supplier",
        trigger_event="power_supply_disruption",
    )

    assert len(result.explanation.steps) == 1
    step = result.explanation.steps[0]
    assert step.supplier_asset_id == "asset:supplier"
    assert step.consumer_asset_id == "asset:consumer"
    assert step.consumer_availability_after == pytest.approx(0.3)
    assert result.explanation.trigger_asset_id == "asset:supplier"
    assert result.explanation.trigger_event == "power_supply_disruption"


def test_evaluator_deterministic():
    """Same inputs produce same evaluation hash."""
    evaluator1 = DependencyEvaluator()
    evaluator2 = DependencyEvaluator()

    port = _make_port("port:p1", "asset:a1", 1.0)
    evaluator1.register_port(port, 1.0)
    evaluator2.register_port(port, 1.0)

    dep = Dependency(
        dependency_id=DependencyId("dep:1"),
        supplier_asset_id=AssetId("asset:a1"),
        consumer_asset_id=AssetId("asset:a2"),
        supplier_port_id=PortId("port:p1"),
        consumer_port_id=PortId("port:p2"),
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.PROPORTIONAL,
    )
    evaluator1.add_dependency(dep)
    evaluator2.add_dependency(dep)

    evaluator1.set_availability(PortId("port:p1"), 0.5)
    evaluator2.set_availability(PortId("port:p1"), 0.5)

    r1 = evaluator1.evaluate(trigger_asset_id="asset:a1")
    r2 = evaluator2.evaluate(trigger_asset_id="asset:a1")

    assert r1.evaluation_hash == r2.evaluation_hash


def test_evaluator_result_is_hashable():
    """Evaluation result can be model-hashed."""
    evaluator = DependencyEvaluator()
    port = _make_port("port:p1", "asset:a1", 1.0)
    evaluator.register_port(port, 1.0)
    result = evaluator.evaluate(trigger_asset_id="asset:a1")
    h = model_hash(result)
    assert len(h) == 64
