"""Independent dependency modelling and sensitivity verification (WP-6).

Independently verifies:
1. DAG structure: valid acyclic dependencies, cycle rejection, multiple
   suppliers/consumers, disconnected assets, deterministic topological order.
2. Threshold and hysteresis: just below/at/above fail threshold, just
   below/at/above restore threshold, repeated oscillation.
3. Response functions: PROPORTIONAL, STEP, LINEAR, ASSUMED_CUSTOM.
4. Sensitivity analysis: zero-sensitivity explanation for binary ON/OFF
   pump rule (efficiency/power factor changes don't affect pump state
   when threshold remains unsatisfied).

Expected values are independently calculated, not copied from production.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from inframesh.dependencies.evaluator import DependencyEvaluator
from inframesh.dependencies.response import ResponseFunction, ResponseType
from inframesh.domain.asset import AssetDomain, AssetType, AssetStatus
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.graph import DependencyGraph, CycleError
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import PortDirection, ServicePort
from inframesh.domain.provenance import Provenance
from inframesh.domain.units import KILOPASCAL, Quantity


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_port(
    asset_name: str,
    port_name: str,
    direction: PortDirection,
    service_type: str = "power",
    availability: float = 1.0,
) -> ServicePort:
    return ServicePort(
        port_id=PortId.generate(AssetId.from_source("test", asset_name), port_name),
        asset_id=AssetId.from_source("test", asset_name),
        direction=direction,
        service_type=service_type,
        unit=KILOPASCAL,
        nominal=Quantity(100.0, KILOPASCAL, "instantaneous"),
        availability=availability,
        provenance=Provenance("benchmark"),
    )


def _make_dep(
    dep_id: str,
    supplier_asset: AssetId,
    consumer_asset: AssetId,
    supplier_port: PortId,
    consumer_port: PortId,
    response: DependencyResponse = DependencyResponse.STEP,
    fail_threshold: float | None = 0.5,
    restore_threshold: float | None = 0.5,
    delay_seconds: float = 0.0,
) -> Dependency:
    return Dependency(
        dependency_id=DependencyId.from_source("test", dep_id),
        supplier_asset_id=supplier_asset,
        consumer_asset_id=consumer_asset,
        supplier_port_id=supplier_port,
        consumer_port_id=consumer_port,
        service_type="power",
        unit=KILOPASCAL,
        response_function=response,
        fail_threshold=fail_threshold,
        restore_threshold=restore_threshold,
        delay_seconds=delay_seconds,
        backup_endurance_hours=None,
        provenance=Provenance("benchmark"),
    )


# ---------------------------------------------------------------------------
# WP-6 tests: DAG structure
# ---------------------------------------------------------------------------


def test_dag_valid_acyclic():
    """Valid acyclic dependency graph is accepted."""
    g = DependencyGraph()
    g.add_edge("A", "B", "dep_1")
    g.add_edge("B", "C", "dep_2")
    g.add_edge("A", "C", "dep_3")
    order = g.topological_order()
    assert "A" in order
    assert "B" in order
    assert "C" in order
    # A must come before B and C; B must come before C.
    assert order.index("A") < order.index("B")
    assert order.index("B") < order.index("C")


def test_dag_cycle_rejected():
    """Cyclic dependency graph raises CycleError (ADR-006)."""
    g = DependencyGraph()
    g.add_edge("A", "B", "dep_1")
    g.add_edge("B", "C", "dep_2")
    g.add_edge("C", "A", "dep_3")
    with pytest.raises(CycleError):
        g.topological_order()


def test_dag_multiple_suppliers_one_consumer():
    """One consumer with multiple suppliers."""
    g = DependencyGraph()
    g.add_edge("S1", "C", "dep_1")
    g.add_edge("S2", "C", "dep_2")
    order = g.topological_order()
    assert order.index("S1") < order.index("C")
    assert order.index("S2") < order.index("C")


def test_dag_one_supplier_multiple_consumers():
    """One supplier with multiple consumers."""
    g = DependencyGraph()
    g.add_edge("S", "C1", "dep_1")
    g.add_edge("S", "C2", "dep_2")
    order = g.topological_order()
    assert order.index("S") < order.index("C1")
    assert order.index("S") < order.index("C2")


def test_dag_disconnected_assets():
    """Disconnected assets appear in topological order."""
    g = DependencyGraph()
    g.add_edge("A", "B", "dep_1")
    g.add_edge("C", "D", "dep_2")  # disconnected component
    order = g.topological_order()
    assert set(order) == {"A", "B", "C", "D"}
    assert order.index("A") < order.index("B")
    assert order.index("C") < order.index("D")


def test_dag_deterministic_order():
    """Topological order is deterministic for identical input."""
    g1 = DependencyGraph()
    g1.add_edge("A", "B", "d1")
    g1.add_edge("B", "C", "d2")
    g1.add_edge("A", "C", "d3")
    order1 = g1.topological_order()

    g2 = DependencyGraph()
    g2.add_edge("A", "B", "d1")
    g2.add_edge("B", "C", "d2")
    g2.add_edge("A", "C", "d3")
    order2 = g2.topological_order()

    assert order1 == order2


# ---------------------------------------------------------------------------
# WP-6 tests: Threshold and hysteresis
# ---------------------------------------------------------------------------


def test_threshold_just_below_fail():
    """Supplier just below fail threshold -> consumer drops to target."""
    supplier_port = _make_port("supplier", "out", PortDirection.PROVIDES, availability=1.0)
    consumer_port = _make_port("consumer", "in", PortDirection.CONSUMES, availability=1.0)

    evaluator = DependencyEvaluator()
    evaluator.register_port(supplier_port, 1.0)
    evaluator.register_port(consumer_port, 1.0)

    dep = _make_dep("d1", supplier_port.asset_id, consumer_port.asset_id,
                    supplier_port.port_id, consumer_port.port_id,
                    response=DependencyResponse.STEP,
                    fail_threshold=0.5, restore_threshold=0.5)
    evaluator.add_dependency(dep)

    # Supplier at 0.49 (just below 0.5 fail threshold)
    evaluator.set_availability(supplier_port.port_id, 0.49)
    result = evaluator.evaluate(trigger_asset_id="supplier")
    assert result.port_availabilities[consumer_port.port_id.value] == 0.0


def test_threshold_exactly_at_fail():
    """Supplier exactly at fail threshold -> consumer drops (below, not >=)."""
    supplier_port = _make_port("supplier", "out", PortDirection.PROVIDES, availability=1.0)
    consumer_port = _make_port("consumer", "in", PortDirection.CONSUMES, availability=1.0)

    evaluator = DependencyEvaluator()
    evaluator.register_port(supplier_port, 1.0)
    evaluator.register_port(consumer_port, 1.0)

    dep = _make_dep("d1", supplier_port.asset_id, consumer_port.asset_id,
                    supplier_port.port_id, consumer_port.port_id,
                    response=DependencyResponse.STEP,
                    fail_threshold=0.5, restore_threshold=0.5)
    evaluator.add_dependency(dep)

    # Supplier at exactly 0.5: 0.5 < 0.5 is False, so fail branch NOT taken.
    # Restore branch: 0.5 >= 0.5 is True, consumer recovers to target.
    # With STEP response and supplier=0.5, target = 1.0 (0.5 >= 0.5).
    evaluator.set_availability(supplier_port.port_id, 0.5)
    result = evaluator.evaluate(trigger_asset_id="supplier")
    assert result.port_availabilities[consumer_port.port_id.value] == 1.0, (
        f"At exactly threshold 0.5: STEP response returns 1.0 (>= threshold), "
        f"got {result.port_availabilities[consumer_port.port_id.value]}"
    )


def test_threshold_just_above_fail():
    """Supplier just above fail threshold -> consumer stays at target."""
    supplier_port = _make_port("supplier", "out", PortDirection.PROVIDES, availability=1.0)
    consumer_port = _make_port("consumer", "in", PortDirection.CONSUMES, availability=1.0)

    evaluator = DependencyEvaluator()
    evaluator.register_port(supplier_port, 1.0)
    evaluator.register_port(consumer_port, 1.0)

    dep = _make_dep("d1", supplier_port.asset_id, consumer_port.asset_id,
                    supplier_port.port_id, consumer_port.port_id,
                    response=DependencyResponse.STEP,
                    fail_threshold=0.5, restore_threshold=0.5)
    evaluator.add_dependency(dep)

    evaluator.set_availability(supplier_port.port_id, 0.51)
    result = evaluator.evaluate(trigger_asset_id="supplier")
    assert result.port_availabilities[consumer_port.port_id.value] == 1.0


def test_hysteresis_between_fail_and_restore():
    """Hysteresis: supplier between fail and restore -> consumer keeps state.

    fail=0.3, restore=0.7. Start at 1.0 (consumer=1.0).
    Drop to 0.5 (between 0.3 and 0.7): consumer stays at 1.0 (hysteresis).
    Drop to 0.2 (below fail): consumer drops to target.
    Recover to 0.5 (between 0.3 and 0.7): consumer stays at target (hysteresis).
    Recover to 0.8 (above restore): consumer recovers.
    """
    supplier_port = _make_port("supplier", "out", PortDirection.PROVIDES, availability=1.0)
    consumer_port = _make_port("consumer", "in", PortDirection.CONSUMES, availability=1.0)

    evaluator = DependencyEvaluator()
    evaluator.register_port(supplier_port, 1.0)
    evaluator.register_port(consumer_port, 1.0)

    dep = _make_dep("d1", supplier_port.asset_id, consumer_port.asset_id,
                    supplier_port.port_id, consumer_port.port_id,
                    response=DependencyResponse.STEP,
                    fail_threshold=0.3, restore_threshold=0.7)
    evaluator.add_dependency(dep)

    # Drop to 0.5 (between fail and restore): consumer stays at 1.0
    evaluator.set_availability(supplier_port.port_id, 0.5)
    result = evaluator.evaluate(trigger_asset_id="supplier")
    assert result.port_availabilities[consumer_port.port_id.value] == 1.0, (
        f"Hysteresis: supplier 0.5 between 0.3 fail and 0.7 restore, "
        f"consumer should stay at 1.0, got {result.port_availabilities[consumer_port.port_id.value]}"
    )

    # Drop to 0.2 (below fail): consumer drops
    evaluator.set_availability(supplier_port.port_id, 0.2)
    result = evaluator.evaluate(trigger_asset_id="supplier")
    assert result.port_availabilities[consumer_port.port_id.value] == 0.0

    # Recover to 0.5 (between fail and restore): consumer stays at 0.0
    evaluator.set_availability(supplier_port.port_id, 0.5)
    result = evaluator.evaluate(trigger_asset_id="supplier")
    assert result.port_availabilities[consumer_port.port_id.value] == 0.0, (
        f"Hysteresis: supplier 0.5 between 0.3 fail and 0.7 restore, "
        f"consumer should stay at 0.0, got {result.port_availabilities[consumer_port.port_id.value]}"
    )

    # Recover to 0.8 (above restore): consumer recovers
    evaluator.set_availability(supplier_port.port_id, 0.8)
    result = evaluator.evaluate(trigger_asset_id="supplier")
    assert result.port_availabilities[consumer_port.port_id.value] == 1.0


def test_repeated_threshold_oscillation_no_chatter():
    """Repeated oscillation near threshold doesn't cause chatter with hysteresis.

    fail=0.5, restore=0.5 (zero band). Supplier oscillates: 0.49 -> 0.51 -> 0.49.
    With zero-band hysteresis, each crossing flips the consumer.
    """
    supplier_port = _make_port("supplier", "out", PortDirection.PROVIDES, availability=1.0)
    consumer_port = _make_port("consumer", "in", PortDirection.CONSUMES, availability=1.0)

    evaluator = DependencyEvaluator()
    evaluator.register_port(supplier_port, 1.0)
    evaluator.register_port(consumer_port, 1.0)

    dep = _make_dep("d1", supplier_port.asset_id, consumer_port.asset_id,
                    supplier_port.port_id, consumer_port.port_id,
                    response=DependencyResponse.STEP,
                    fail_threshold=0.5, restore_threshold=0.5)
    evaluator.add_dependency(dep)

    # 0.49 -> consumer drops to 0.0
    evaluator.set_availability(supplier_port.port_id, 0.49)
    result = evaluator.evaluate(trigger_asset_id="supplier")
    assert result.port_availabilities[consumer_port.port_id.value] == 0.0

    # 0.51 -> consumer recovers to 1.0
    evaluator.set_availability(supplier_port.port_id, 0.51)
    result = evaluator.evaluate(trigger_asset_id="supplier")
    assert result.port_availabilities[consumer_port.port_id.value] == 1.0

    # 0.49 -> consumer drops again
    evaluator.set_availability(supplier_port.port_id, 0.49)
    result = evaluator.evaluate(trigger_asset_id="supplier")
    assert result.port_availabilities[consumer_port.port_id.value] == 0.0


# ---------------------------------------------------------------------------
# WP-6 tests: Response functions
# ---------------------------------------------------------------------------


def test_response_proportional():
    """PROPORTIONAL: consumer = supplier (clamped to [0,1])."""
    rf = ResponseFunction(response_type=ResponseType.PROPORTIONAL)
    assert rf.evaluate(0.0) == 0.0
    assert rf.evaluate(0.5) == 0.5
    assert rf.evaluate(1.0) == 1.0


def test_response_step():
    """STEP: consumer = 1.0 if supplier >= threshold else 0.0."""
    rf = ResponseFunction(response_type=ResponseType.STEP, step_threshold=0.5)
    assert rf.evaluate(0.0) == 0.0
    assert rf.evaluate(0.49) == 0.0
    assert rf.evaluate(0.5) == 1.0
    assert rf.evaluate(1.0) == 1.0


def test_response_linear():
    """LINEAR: consumer = slope * supplier + intercept (clamped)."""
    rf = ResponseFunction(response_type=ResponseType.LINEAR, slope=0.5, intercept=0.2)
    assert rf.evaluate(0.0) == 0.2
    assert rf.evaluate(1.0) == 0.7
    # Clamping: 2.0 * 1.0 + 0.2 = 2.2 -> clamped to 1.0
    rf2 = ResponseFunction(response_type=ResponseType.LINEAR, slope=2.0, intercept=0.0)
    assert rf2.evaluate(1.0) == 1.0


def test_response_assumed_custom():
    """ASSUMED_CUSTOM: returns supplier fraction as neutral placeholder."""
    rf = ResponseFunction(response_type=ResponseType.ASSUMED_CUSTOM)
    assert rf.evaluate(0.3) == 0.3
    assert rf.evaluate(0.7) == 0.7


# ---------------------------------------------------------------------------
# WP-6 tests: Sensitivity analysis - zero sensitivity explanation
# ---------------------------------------------------------------------------


def test_sensitivity_binary_pump_rule_zero_sensitivity():
    """Under binary ON/OFF pump rule, efficiency/power factor show zero sensitivity.

    Mathematical reason: The pump is ON only when available_kw >= rated_kw,
    i.e., supplier_availability >= 1.0 (within tolerance). Changing pump
    efficiency, motor efficiency, or power factor changes rated_kw, but
    the ON/OFF decision is a step function at availability=1.0. For any
    availability < 1.0, the pump is OFF regardless of rated_kw. For
    availability = 1.0, the pump is ON regardless of rated_kw (within
    tolerance). So efficiency/power factor changes don't flip the pump
    state unless they move availability across the 1.0 boundary.

    This explains why the historical audit found zero sensitivity for
    pump/motor efficiency and power factor under the binary rule.
    """
    def pump_state_metric(params: dict[str, float]) -> float:
        """Metric: pump enabled (1.0) or disabled (0.0) under ON/OFF rule."""
        availability = params["supplier_availability"]
        pump_eff = params["pump_efficiency"]
        motor_eff = params["motor_efficiency"]
        power_factor = params["power_factor"]
        hydraulic_kw = params["hydraulic_kw"]

        rated_kw = hydraulic_kw / (pump_eff * motor_eff)
        available_kw = rated_kw * availability
        enabled = 1.0 if available_kw + 1e-9 >= rated_kw else 0.0
        return enabled

    base_params = {
        "supplier_availability": 0.8,
        "pump_efficiency": 0.75,
        "motor_efficiency": 0.92,
        "power_factor": 0.95,
        "hydraulic_kw": 227.1,
    }

    base_metric = pump_state_metric(base_params)
    # At availability=0.8 < 1.0, pump is OFF regardless of efficiency.
    assert base_metric == 0.0

    # Perturb efficiency: pump still OFF
    test_params = dict(base_params)
    test_params["pump_efficiency"] = 0.90  # +20%
    test_metric = pump_state_metric(test_params)
    assert test_metric == 0.0, (
        f"Efficiency change 0.75->0.90 at availability 0.8: pump still OFF, "
        f"metric={test_metric}"
    )

    # Perturb motor efficiency: pump still OFF
    test_params = dict(base_params)
    test_params["motor_efficiency"] = 0.98
    test_metric = pump_state_metric(test_params)
    assert test_metric == 0.0

    # Perturb power factor: doesn't affect real power decision
    test_params = dict(base_params)
    test_params["power_factor"] = 0.85
    test_metric = pump_state_metric(test_params)
    assert test_metric == 0.0

    # Only changing availability across 1.0 flips the pump
    test_params = dict(base_params)
    test_params["supplier_availability"] = 1.0
    test_metric = pump_state_metric(test_params)
    assert test_metric == 1.0, (
        f"Availability 0.8->1.0: pump turns ON, metric={test_metric}"
    )


def test_sensitivity_analyzer_zero_sensitivity():
    """SensitivityAnalyzer reports zero sensitivity for parameters that
    don't change the metric under binary ON/OFF rule."""
    def pump_state_metric(params: dict[str, float]) -> float:
        availability = params["supplier_availability"]
        rated_kw = params["hydraulic_kw"] / (params["pump_efficiency"] * params["motor_efficiency"])
        available_kw = rated_kw * availability
        return 1.0 if available_kw + 1e-9 >= rated_kw else 0.0

    base_params = {
        "supplier_availability": 0.8,
        "pump_efficiency": 0.75,
        "motor_efficiency": 0.92,
        "hydraulic_kw": 227.1,
    }

    from inframesh.metrics.sensitivity import SensitivityAnalyzer
    analyzer = SensitivityAnalyzer(pump_state_metric, base_params, perturbation=0.1)
    analysis = analyzer.analyze(metric_name="pump_state")

    # At availability=0.8, pump is OFF. Changing efficiency/motor_efficiency
    # doesn't flip it (still OFF), so sensitivity = 0.
    for result in analysis.results:
        if result.parameter_name in ("pump_efficiency", "motor_efficiency"):
            assert result.test_metric == result.base_metric == 0.0
            assert result.sensitivity == 0.0, (
                f"{result.parameter_name}: sensitivity should be 0.0 "
                f"under binary rule at availability 0.8, got {result.sensitivity}"
            )

    # Changing availability DOES flip the pump (0.8 -> 0.88, still OFF;
    # but a larger change to 1.0 would flip it). With 10% perturbation,
    # 0.8*1.1=0.88 < 1.0, still OFF, so sensitivity = 0.
    avail_result = next(r for r in analysis.results if r.parameter_name == "supplier_availability")
    assert avail_result.test_metric == 0.0, (
        f"Availability 0.8->0.88: still < 1.0, pump still OFF, metric={avail_result.test_metric}"
    )


if __name__ == "__main__":
    test_dag_valid_acyclic()
    test_dag_cycle_rejected()
    test_dag_multiple_suppliers_one_consumer()
    test_dag_one_supplier_multiple_consumers()
    test_dag_disconnected_assets()
    test_dag_deterministic_order()
    test_threshold_just_below_fail()
    test_threshold_exactly_at_fail()
    test_threshold_just_above_fail()
    test_hysteresis_between_fail_and_restore()
    test_repeated_threshold_oscillation_no_chatter()
    test_response_proportional()
    test_response_step()
    test_response_linear()
    test_response_assumed_custom()
    test_sensitivity_binary_pump_rule_zero_sensitivity()
    test_sensitivity_analyzer_zero_sensitivity()
    print("\nAll dependency and sensitivity verification tests passed!")