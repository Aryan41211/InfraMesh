"""Independent power-water coupling verification (WP-4).

Independently verifies the electricity-to-water pump coupling logic
without importing the production coupling for expected values.

Verifies:
1. ON/OFF capacity rule: available_kw = rated_kw * supplier_availability,
   pump enabled iff available_kw >= rated_kw (within tolerance).
2. Rated electrical kW: P_elec = P_hydraulic / (eta_pump * eta_motor).
3. Full availability (1.0) -> pump ON.
4. Zero availability (0.0) -> pump OFF.
5. Partial availability (< 1.0) -> pump OFF (binary rule).
6. Threshold boundary at exactly 1.0 -> pump ON.
7. Floating-point tolerance boundary (1e-9 kW).
8. Dependency evaluator: STEP response, DAG ordering, hysteresis.
9. Event ordering: supplier-before-consumer.

Expected values are independently calculated, not copied from the
production implementation.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from inframesh.coupling.contracts import (
    CouplingPortPair,
    PumpPowerDecision,
    PumpRating,
    PumpResponseModel,
)
from inframesh.coupling.pump_power import PumpPowerCoupling
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import ServicePort, PortDirection
from inframesh.domain.units import KILOPASCAL, Quantity
from inframesh.domain.provenance import Provenance

from inframesh.dependencies.evaluator import DependencyEvaluator
from inframesh.dependencies.response import ResponseFunction, ResponseType
from inframesh.domain.dependency import Dependency, DependencyResponse


# ---------------------------------------------------------------------------
# Independent mathematical reference: rated electrical power
# ---------------------------------------------------------------------------

def rated_electrical_kw(
    hydraulic_kw: float,
    pump_efficiency: float,
    motor_efficiency: float,
) -> float:
    """Independent reference: P_elec = P_hydraulic / (eta_pump * eta_motor)."""
    return hydraulic_kw / (pump_efficiency * motor_efficiency)


def on_off_decision(
    rated_kw: float,
    supplier_availability: float,
    tolerance_kw: float = 1e-9,
) -> bool:
    """Independent reference: pump ON iff available_kw >= rated_kw.

    available_kw = rated_kw * supplier_availability.
    Enabled when available_kw + tolerance_kw >= rated_kw.
    """
    available_kw = rated_kw * supplier_availability
    return available_kw + tolerance_kw >= rated_kw


# ---------------------------------------------------------------------------
# Fixtures: pump 335 rating matching InfraMesh experiment config
# ---------------------------------------------------------------------------

PUMP_HYDRAULIC_KW = 227.1
PUMP_EFFICIENCY = 0.75
MOTOR_EFFICIENCY = 0.92
RATED_ELECTRICAL_KW = rated_electrical_kw(
    PUMP_HYDRAULIC_KW, PUMP_EFFICIENCY, MOTOR_EFFICIENCY
)
# Expected: 227.1 / (0.75 * 0.92) = 329.1304... kW
# Config pump_load_kw = 329.13 kW (rounded)


def _make_coupling(
    tolerance_kw: float = 1e-9,
) -> PumpPowerCoupling:
    """Build a PumpPowerCoupling matching the experiment config."""
    supplier_asset = AssetId.from_source("power:bus", "10")
    consumer_asset = AssetId.from_source("water:pump", "335")
    ports = CouplingPortPair(
        supplier_asset_id=supplier_asset,
        supplier_port_id=PortId.generate(supplier_asset, "power_available"),
        consumer_asset_id=consumer_asset,
        consumer_port_id=PortId.generate(consumer_asset, "water_flow"),
    )
    rating = PumpRating(
        pump_asset_id=consumer_asset,
        rated_hydraulic_kw=PUMP_HYDRAULIC_KW,
        design_flow_m3s=0.8832627496,
        design_head_m=26.2128,
        pump_efficiency=PUMP_EFFICIENCY,
        motor_efficiency=MOTOR_EFFICIENCY,
        power_factor=0.95,
        provenance=Provenance("benchmark"),
    )
    return PumpPowerCoupling(
        coupling_id="coupling:pump_335",
        ports=ports,
        rating=rating,
        tolerance_kw=tolerance_kw,
    )


# ---------------------------------------------------------------------------
# WP-4 tests
# ---------------------------------------------------------------------------

def test_rated_electrical_kw_matches_config():
    """Rated electrical kW from efficiency chain matches experiment config.

    Independent calculation: 227.1 / (0.75 * 0.92) = 329.1304... kW.
    Config pump_load_kw = 329.13 kW (rounded to 2 dp).
    """
    assert abs(RATED_ELECTRICAL_KW - 329.13) < 0.01, (
        f"Rated electrical kW {RATED_ELECTRICAL_KW:.4f} != config 329.13 kW"
    )
    print(f"  Rated electrical kW: {RATED_ELECTRICAL_KW:.6f} kW")


def test_coupling_full_availability_pump_on():
    """Full electrical availability (1.0) -> pump enabled.

    available_kw = 329.13 * 1.0 = 329.13 kW >= 329.13 kW rated.
    """
    coupling = _make_coupling()
    decision = coupling.evaluate(simulation_time=0.0, supplier_availability=1.0)

    assert decision.enabled is True
    assert decision.reason == "capacity_met"
    assert abs(decision.available_power_kw - RATED_ELECTRICAL_KW) < 1e-6
    assert decision.supplier_availability == 1.0


def test_coupling_zero_availability_pump_off():
    """Zero electrical availability (0.0) -> pump disabled.

    available_kw = 329.13 * 0.0 = 0.0 kW < 329.13 kW rated.
    """
    coupling = _make_coupling()
    decision = coupling.evaluate(simulation_time=0.0, supplier_availability=0.0)

    assert decision.enabled is False
    assert decision.reason == "insufficient_capacity"
    assert decision.available_power_kw == 0.0


def test_coupling_partial_availability_pump_off():
    """Partial electrical availability (0.5) -> pump disabled.

    Binary ON/OFF rule: partial power does not produce partial flow.
    available_kw = 329.13 * 0.5 = 164.57 kW < 329.13 kW rated.
    """
    coupling = _make_coupling()
    decision = coupling.evaluate(simulation_time=0.0, supplier_availability=0.5)

    assert decision.enabled is False
    assert decision.reason == "insufficient_capacity"
    assert abs(decision.available_power_kw - RATED_ELECTRICAL_KW * 0.5) < 1e-6


def test_coupling_near_full_availability_pump_off():
    """99.999% availability -> pump disabled (binary rule, no proportional flow).

    available_kw = 329.13 * 0.99999 = 329.1267... kW < 329.13 kW rated.
    The pump is OFF even though availability is nearly 100%.
    """
    coupling = _make_coupling()
    decision = coupling.evaluate(
        simulation_time=0.0, supplier_availability=0.99999
    )

    assert decision.enabled is False
    assert decision.reason == "insufficient_capacity"


def test_coupling_tolerance_boundary():
    """Floating-point tolerance boundary (tolerance_kw = 1e-9 kW).

    At availability = 1.0 - 1e-9/rated_kw, available_kw is just below
    rated_kw. The tolerance of 1e-9 kW bridges this gap.
    """
    coupling = _make_coupling()
    # Availability just below 1.0 such that available_kw is within
    # tolerance_kw of rated_kw.
    availability = 1.0 - (1e-9 / RATED_ELECTRICAL_KW)
    decision = coupling.evaluate(
        simulation_time=0.0, supplier_availability=availability
    )

    # With tolerance_kw=1e-9, available_kw + 1e-9 >= rated_kw should hold
    available_kw = RATED_ELECTRICAL_KW * availability
    expected_enabled = available_kw + 1e-9 >= RATED_ELECTRICAL_KW
    assert decision.enabled == expected_enabled


def test_coupling_invalid_availability_rejected():
    """Availability outside [0, 1] raises ValueError."""
    coupling = _make_coupling()
    with pytest.raises(ValueError):
        coupling.evaluate(simulation_time=0.0, supplier_availability=1.5)
    with pytest.raises(ValueError):
        coupling.evaluate(simulation_time=0.0, supplier_availability=-0.1)


def test_independent_on_off_rule_matches_production():
    """Independent ON/OFF rule matches production PumpPowerCoupling.evaluate.

    The independent reference and the production implementation must agree
    across the full availability range.
    """
    coupling = _make_coupling()
    for availability in [0.0, 0.1, 0.5, 0.9, 0.99, 0.999, 1.0]:
        decision = coupling.evaluate(
            simulation_time=0.0, supplier_availability=availability
        )
        expected = on_off_decision(RATED_ELECTRICAL_KW, availability)
        assert decision.enabled == expected, (
            f"Availability {availability}: production={decision.enabled}, "
            f"independent={expected}"
        )


def test_dependency_evaluator_step_response():
    """Dependency evaluator STEP response: consumer = 1 if supplier >= threshold.

    Independent verification of STEP response function.
    """
    # Supplier port at availability 1.0
    supplier_port = ServicePort(
        port_id=PortId.generate(AssetId.from_source("power:bus", "10"), "power_available"),
        asset_id=AssetId.from_source("power:bus", "10"),
        direction=PortDirection.PROVIDES,
        service_type="power_available",
        unit=KILOPASCAL,
        nominal=Quantity(329.13, KILOPASCAL, "instantaneous"),
        availability=1.0,
        provenance=Provenance("benchmark"),
    )
    # Consumer port at availability 1.0 initially
    consumer_port = ServicePort(
        port_id=PortId.generate(AssetId.from_source("water:pump", "335"), "water_flow"),
        asset_id=AssetId.from_source("water:pump", "335"),
        direction=PortDirection.PROVIDES,
        service_type="water_flow",
        unit=KILOPASCAL,
        nominal=Quantity(0.8832627496, KILOPASCAL, "instantaneous"),
        availability=1.0,
        provenance=Provenance("benchmark"),
    )

    evaluator = DependencyEvaluator()
    evaluator.register_port(supplier_port, 1.0)
    evaluator.register_port(consumer_port, 1.0)

    dep = Dependency(
        dependency_id=DependencyId.from_source("test", "dep_1"),
        supplier_asset_id=supplier_port.asset_id,
        consumer_asset_id=consumer_port.asset_id,
        supplier_port_id=supplier_port.port_id,
        consumer_port_id=consumer_port.port_id,
        service_type="power_available",
        unit=KILOPASCAL,
        response_function=DependencyResponse.STEP,
        fail_threshold=0.5,
        restore_threshold=0.5,
        delay_seconds=0.0,
        backup_endurance_hours=None,
        provenance=Provenance("benchmark"),
    )
    evaluator.add_dependency(dep)

    # Supplier at 1.0 -> consumer should stay at 1.0 (above threshold)
    result = evaluator.evaluate(trigger_asset_id="power:bus:10")
    assert result.cycles_detected is False
    consumer_avail = result.port_availabilities[consumer_port.port_id.value]
    assert consumer_avail == 1.0, (
        f"Supplier at 1.0 >= threshold 0.5, consumer should be 1.0, "
        f"got {consumer_avail}"
    )


def test_dependency_evaluator_step_below_threshold():
    """STEP response: supplier below fail threshold -> consumer drops."""
    supplier_port = ServicePort(
        port_id=PortId.generate(AssetId.from_source("power:bus", "10"), "power_available"),
        asset_id=AssetId.from_source("power:bus", "10"),
        direction=PortDirection.PROVIDES,
        service_type="power_available",
        unit=KILOPASCAL,
        nominal=Quantity(329.13, KILOPASCAL, "instantaneous"),
        availability=1.0,
        provenance=Provenance("benchmark"),
    )
    consumer_port = ServicePort(
        port_id=PortId.generate(AssetId.from_source("water:pump", "335"), "water_flow"),
        asset_id=AssetId.from_source("water:pump", "335"),
        direction=PortDirection.PROVIDES,
        service_type="water_flow",
        unit=KILOPASCAL,
        nominal=Quantity(0.8832627496, KILOPASCAL, "instantaneous"),
        availability=1.0,
        provenance=Provenance("benchmark"),
    )

    evaluator = DependencyEvaluator()
    evaluator.register_port(supplier_port, 1.0)
    evaluator.register_port(consumer_port, 1.0)

    dep = Dependency(
        dependency_id=DependencyId.from_source("test", "dep_1"),
        supplier_asset_id=supplier_port.asset_id,
        consumer_asset_id=consumer_port.asset_id,
        supplier_port_id=supplier_port.port_id,
        consumer_port_id=consumer_port.port_id,
        service_type="power_available",
        unit=KILOPASCAL,
        response_function=DependencyResponse.STEP,
        fail_threshold=0.5,
        restore_threshold=0.5,
        delay_seconds=0.0,
        backup_endurance_hours=None,
        provenance=Provenance("benchmark"),
    )
    evaluator.add_dependency(dep)

    # Supplier drops to 0.3 (below 0.5 fail threshold) -> consumer drops to 0.0
    evaluator.set_availability(supplier_port.port_id, 0.3)
    result = evaluator.evaluate(trigger_asset_id="power:bus:10")
    consumer_avail = result.port_availabilities[consumer_port.port_id.value]
    assert consumer_avail == 0.0, (
        f"Supplier at 0.3 < threshold 0.5, consumer should drop to 0.0, "
        f"got {consumer_avail}"
    )


def test_dependency_evaluator_hysteresis():
    """Hysteresis: consumer stays OFF between fail and restore thresholds.

    fail_threshold=0.5, restore_threshold=0.8.
    Supplier at 0.6 (between thresholds) -> consumer keeps current state.
    """
    supplier_port = ServicePort(
        port_id=PortId.generate(AssetId.from_source("power:bus", "10"), "power_available"),
        asset_id=AssetId.from_source("power:bus", "10"),
        direction=PortDirection.PROVIDES,
        service_type="power_available",
        unit=KILOPASCAL,
        nominal=Quantity(329.13, KILOPASCAL, "instantaneous"),
        availability=1.0,
        provenance=Provenance("benchmark"),
    )
    consumer_port = ServicePort(
        port_id=PortId.generate(AssetId.from_source("water:pump", "335"), "water_flow"),
        asset_id=AssetId.from_source("water:pump", "335"),
        direction=PortDirection.PROVIDES,
        service_type="water_flow",
        unit=KILOPASCAL,
        nominal=Quantity(0.8832627496, KILOPASCAL, "instantaneous"),
        availability=1.0,
        provenance=Provenance("benchmark"),
    )

    evaluator = DependencyEvaluator()
    evaluator.register_port(supplier_port, 1.0)
    evaluator.register_port(consumer_port, 1.0)

    dep = Dependency(
        dependency_id=DependencyId.from_source("test", "dep_1"),
        supplier_asset_id=supplier_port.asset_id,
        consumer_asset_id=consumer_port.asset_id,
        supplier_port_id=supplier_port.port_id,
        consumer_port_id=consumer_port.port_id,
        service_type="power_available",
        unit=KILOPASCAL,
        response_function=DependencyResponse.STEP,
        fail_threshold=0.5,
        restore_threshold=0.8,
        delay_seconds=0.0,
        backup_endurance_hours=None,
        provenance=Provenance("benchmark"),
    )
    evaluator.add_dependency(dep)

    # Drop supplier below fail threshold -> consumer drops
    evaluator.set_availability(supplier_port.port_id, 0.3)
    result = evaluator.evaluate(trigger_asset_id="power:bus:10")
    assert result.port_availabilities[consumer_port.port_id.value] == 0.0

    # Supplier recovers to 0.6 (between 0.5 fail and 0.8 restore)
    # Hysteresis: consumer should STAY at 0.0, not recover
    evaluator.set_availability(supplier_port.port_id, 0.6)
    result = evaluator.evaluate(trigger_asset_id="power:bus:10")
    consumer_avail = result.port_availabilities[consumer_port.port_id.value]
    assert consumer_avail == 0.0, (
        f"Hysteresis: supplier at 0.6 (between 0.5 fail and 0.8 restore), "
        f"consumer should stay at 0.0, got {consumer_avail}"
    )

    # Supplier recovers to 0.9 (above 0.8 restore) -> consumer recovers
    evaluator.set_availability(supplier_port.port_id, 0.9)
    result = evaluator.evaluate(trigger_asset_id="power:bus:10")
    consumer_avail = result.port_availabilities[consumer_port.port_id.value]
    assert consumer_avail == 1.0, (
        f"Supplier at 0.9 >= restore 0.8, consumer should recover to 1.0, "
        f"got {consumer_avail}"
    )


def test_dependency_evaluator_dag_ordering():
    """Dependencies evaluated in topological order (supplier before consumer).

    Chain: power_bus -> pump -> junction. Power bus availability change
    must propagate to pump before junction is evaluated.
    """
    bus_port = ServicePort(
        port_id=PortId.generate(AssetId.from_source("power:bus", "10"), "power_available"),
        asset_id=AssetId.from_source("power:bus", "10"),
        direction=PortDirection.PROVIDES,
        service_type="power_available",
        unit=KILOPASCAL,
        nominal=Quantity(329.13, KILOPASCAL, "instantaneous"),
        availability=1.0,
        provenance=Provenance("benchmark"),
    )
    pump_port = ServicePort(
        port_id=PortId.generate(AssetId.from_source("water:pump", "335"), "water_flow"),
        asset_id=AssetId.from_source("water:pump", "335"),
        direction=PortDirection.PROVIDES,
        service_type="water_flow",
        unit=KILOPASCAL,
        nominal=Quantity(0.8832627496, KILOPASCAL, "instantaneous"),
        availability=1.0,
        provenance=Provenance("benchmark"),
    )
    junction_port = ServicePort(
        port_id=PortId.generate(AssetId.from_source("water:junction", "10"), "pressure_consumed"),
        asset_id=AssetId.from_source("water:junction", "10"),
        direction=PortDirection.CONSUMES,
        service_type="pressure_consumed",
        unit=KILOPASCAL,
        nominal=Quantity(20.0, KILOPASCAL, "instantaneous"),
        availability=1.0,
        provenance=Provenance("benchmark"),
    )

    evaluator = DependencyEvaluator()
    evaluator.register_port(bus_port, 1.0)
    evaluator.register_port(pump_port, 1.0)
    evaluator.register_port(junction_port, 1.0)

    dep1 = Dependency(
        dependency_id=DependencyId.from_source("test", "bus_to_pump"),
        supplier_asset_id=bus_port.asset_id,
        consumer_asset_id=pump_port.asset_id,
        supplier_port_id=bus_port.port_id,
        consumer_port_id=pump_port.port_id,
        service_type="power_available",
        unit=KILOPASCAL,
        response_function=DependencyResponse.STEP,
        fail_threshold=0.5,
        restore_threshold=0.5,
        delay_seconds=0.0,
        backup_endurance_hours=None,
        provenance=Provenance("benchmark"),
    )
    dep2 = Dependency(
        dependency_id=DependencyId.from_source("test", "pump_to_junction"),
        supplier_asset_id=pump_port.asset_id,
        consumer_asset_id=junction_port.asset_id,
        supplier_port_id=pump_port.port_id,
        consumer_port_id=junction_port.port_id,
        service_type="water_flow",
        unit=KILOPASCAL,
        response_function=DependencyResponse.PROPORTIONAL,
        fail_threshold=None,
        restore_threshold=None,
        delay_seconds=0.0,
        backup_endurance_hours=None,
        provenance=Provenance("benchmark"),
    )
    evaluator.add_dependency(dep1)
    evaluator.add_dependency(dep2)

    # Drop bus availability -> pump drops -> junction drops (propagated through DAG)
    evaluator.set_availability(bus_port.port_id, 0.0)
    result = evaluator.evaluate(trigger_asset_id="power:bus:10")

    assert result.cycles_detected is False
    assert result.port_availabilities[pump_port.port_id.value] == 0.0
    assert result.port_availabilities[junction_port.port_id.value] == 0.0


def test_dependency_evaluator_cycle_rejected():
    """Cyclic dependency graph is rejected (ADR-006)."""
    a_port = ServicePort(
        port_id=PortId.generate(AssetId.from_source("test", "a"), "port"),
        asset_id=AssetId.from_source("test", "a"),
        direction=PortDirection.PROVIDES,
        service_type="test",
        unit=KILOPASCAL,
        availability=1.0,
        provenance=Provenance("benchmark"),
    )
    b_port = ServicePort(
        port_id=PortId.generate(AssetId.from_source("test", "b"), "port"),
        asset_id=AssetId.from_source("test", "b"),
        direction=PortDirection.PROVIDES,
        service_type="test",
        unit=KILOPASCAL,
        availability=1.0,
        provenance=Provenance("benchmark"),
    )

    evaluator = DependencyEvaluator()
    evaluator.register_port(a_port, 1.0)
    evaluator.register_port(b_port, 1.0)

    dep_ab = Dependency(
        dependency_id=DependencyId.from_source("test", "ab"),
        supplier_asset_id=a_port.asset_id,
        consumer_asset_id=b_port.asset_id,
        supplier_port_id=a_port.port_id,
        consumer_port_id=b_port.port_id,
        service_type="test",
        unit=KILOPASCAL,
        response_function=DependencyResponse.PROPORTIONAL,
        fail_threshold=None,
        restore_threshold=None,
        delay_seconds=0.0,
        backup_endurance_hours=None,
        provenance=Provenance("benchmark"),
    )
    dep_ba = Dependency(
        dependency_id=DependencyId.from_source("test", "ba"),
        supplier_asset_id=b_port.asset_id,
        consumer_asset_id=a_port.asset_id,
        supplier_port_id=b_port.port_id,
        consumer_port_id=a_port.port_id,
        service_type="test",
        unit=KILOPASCAL,
        response_function=DependencyResponse.PROPORTIONAL,
        fail_threshold=None,
        restore_threshold=None,
        delay_seconds=0.0,
        backup_endurance_hours=None,
        provenance=Provenance("benchmark"),
    )
    evaluator.add_dependency(dep_ab)
    evaluator.add_dependency(dep_ba)

    result = evaluator.evaluate(trigger_asset_id="test:a")
    assert result.cycles_detected is True
    assert result.dependencies_evaluated == 0


if __name__ == "__main__":
    test_rated_electrical_kw_matches_config()
    test_coupling_full_availability_pump_on()
    test_coupling_zero_availability_pump_off()
    test_coupling_partial_availability_pump_off()
    test_coupling_near_full_availability_pump_off()
    test_coupling_tolerance_boundary()
    test_coupling_invalid_availability_rejected()
    test_independent_on_off_rule_matches_production()
    test_dependency_evaluator_step_response()
    test_dependency_evaluator_step_below_threshold()
    test_dependency_evaluator_hysteresis()
    test_dependency_evaluator_dag_ordering()
    test_dependency_evaluator_cycle_rejected()
    print("\nAll coupling verification tests passed!")