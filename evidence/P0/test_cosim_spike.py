"""P0 co-simulation spike tests.

Verifies the deterministic coordinator-to-adapter exchange in cosim_spike.py:
- one authoritative clock (integer ticks, seconds)
- deterministic event ordering (same timestamp)
- explicit time units
- typed adapter inputs/outputs
- power -> pump -> water assumed dependency
- fixed-seed repeatability
- DAG validation and cycle rejection
"""
import pytest

from cosim_spike import (
    Coordinator,
    Event,
    EventType,
    PowerAdapter,
    WaterAdapter,
    RoadAdapter,
    AdapterInput,
    AdapterResult,
    run_scenario,
    CycleError,
    content_hash,
    DependencyGraph,
    TICK_UNIT,
    T0,
    pump_availability_rule,
)


# ---------------- Clock and time units ----------------

def test_clock_uses_integer_ticks_seconds():
    assert TICK_UNIT == "seconds"
    assert T0 == 0


def test_coordinator_owns_single_clock():
    c = run_scenario(seed=7)
    ticks = [r["tick"] for r in c.event_log]
    assert all(isinstance(t, int) for t in ticks)
    assert max(ticks) <= 20  # horizon


# ---------------- Deterministic event ordering ----------------

def test_same_timestamp_event_order_is_deterministic():
    c = Coordinator(seed=1)
    c.schedule(Event(tick=5, event_type=EventType.METRIC, name="m"))
    c.schedule(Event(tick=5, event_type=EventType.EXOGENOUS, name="e"))
    c.schedule(Event(tick=5, event_type=EventType.PERSIST, name="p"))
    c.schedule(Event(tick=5, event_type=EventType.DEPENDENCY, name="d"))
    c.schedule(Event(tick=5, event_type=EventType.SOLVE, name="s"))
    c.schedule(Event(tick=5, event_type=EventType.REPAIR, name="r"))

    ordered = sorted(c.events, key=lambda ev: ev.sort_key())
    types = [ev.event_type for ev in ordered]
    expected = [EventType.EXOGENOUS, EventType.REPAIR, EventType.SOLVE,
                EventType.DEPENDENCY, EventType.METRIC, EventType.PERSIST]
    assert types == expected


# ---------------- Typed adapter I/O ----------------

def test_adapter_input_has_tick_unit_payload():
    inp = AdapterInput(tick=3, unit="seconds", payload={"a": 1})
    assert inp.tick == 3
    assert inp.unit == "seconds"
    assert inp.payload == {"a": 1}


def test_adapter_result_fields():
    res = AdapterResult(
        adapter="power", requested_tick=3, actual_tick=3, unit="seconds",
        status="ok", output={"x": 1}, warnings=[], content_hash="abc",
    )
    assert res.adapter == "power"
    assert res.requested_tick == res.actual_tick == 3
    assert res.status == "ok"


# ---------------- Power -> pump -> water assumed dependency ----------------

def test_power_disruption_propagates_to_water_via_assumed_rule():
    c = run_scenario(seed=42)
    power = c.results.get("power")
    water = c.results.get("water")
    assert power is not None
    assert water is not None
    assert power.output["power_availability_fraction"] == 0.0
    # Pump rule: power disrupted but 5s elapsed << 4h backup -> pump still available.
    expected_pump = pump_availability_rule(0.0, backup_endurance_hours=4.0,
                                           elapsed_hours=5 / 3600.0)
    assert abs(water.output["pump_available"] - expected_pump) < 1e-9
    assert abs(water.output["pressure_service_fraction"] - expected_pump) < 1e-9


def test_no_disruption_gives_full_service():
    c = Coordinator(seed=1, horizon=10)
    c.graph.add_edge("power", "pump")
    c.graph.add_edge("pump", "water")
    c.schedule(Event(tick=5, event_type=EventType.SOLVE,
                     name="solve_power",
                     payload={"adapter": "power", "inputs": {"disruption": False}}))
    c.schedule(Event(tick=5, event_type=EventType.SOLVE,
                     name="solve_water",
                     payload={"adapter": "water",
                              "inputs": {}}))
    c.run()
    power = c.results.get("power")
    water = c.results.get("water")
    assert power.output["power_availability_fraction"] == 1.0
    assert water.output["pressure_service_fraction"] == 1.0


def test_pump_availability_rule_is_explicit_assumption():
    # Full power -> full pump
    assert pump_availability_rule(1.0, backup_endurance_hours=4, elapsed_hours=0) == 1.0
    # Backup depleted -> no pump
    assert pump_availability_rule(0.5, backup_endurance_hours=4, elapsed_hours=4) == 0.0
    # Mid-point linear decay
    assert pump_availability_rule(0.5, backup_endurance_hours=4, elapsed_hours=2) == 0.5


# ---------------- Fixed-seed repeatability ----------------

def test_fixed_seed_repeatability():
    c1 = run_scenario(seed=99)
    c2 = run_scenario(seed=99)
    assert c1.event_log == c2.event_log
    assert c1.results["power"].content_hash == c2.results["power"].content_hash
    assert c1.results["water"].content_hash == c2.results["water"].content_hash


# ---------------- DAG validation and cycle rejection ----------------

def test_dag_topological_order_is_valid():
    dg = DependencyGraph()
    dg.add_edge("power", "pump")
    dg.add_edge("pump", "water")
    order = dg.topological_order()
    assert order.index("power") < order.index("pump")
    assert order.index("pump") < order.index("water")


def test_dag_cycle_is_rejected():
    dg = DependencyGraph()
    dg.add_edge("a", "b")
    dg.add_edge("b", "c")
    dg.add_edge("c", "a")  # cycle
    with pytest.raises(CycleError):
        dg.topological_order()
    assert dg.has_cycle() is True


# ---------------- Road adapter (real NetworkX) ----------------

def test_road_adapter_uses_real_networkx():
    r = RoadAdapter()
    res = r.solve(tick=10, inputs={"closed_edge": ("B", "C")})
    assert res.adapter == "road"
    # Closing B-C disconnects A-B from C-D? A-B, C-D remain; A-B-C-D broken -> disconnected
    assert res.output["graph_connected"] is False


def test_road_adapter_connected_when_no_closure():
    r = RoadAdapter()
    res = r.solve(tick=10, inputs={"closed_edge": None})
    assert res.output["graph_connected"] is True
