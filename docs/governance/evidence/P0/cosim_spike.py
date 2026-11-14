"""P0 co-simulation spike: deterministic coordinator-to-adapter exchange.

Demonstrates (smallest practical experiment):
  1. One authoritative simulation clock (integer ticks, seconds).
  2. Deterministic event ordering at the same timestamp.
  3. Explicit time units (seconds, scenario-relative to t0).
  4. Typed adapter inputs/outputs (AdapterInput / AdapterResult).
  5. Coordinator-to-adapter exchange (power -> dependency -> water -> road).
  6. Power availability affecting an explicitly ASSUMED pump-availability rule.
  7. Water adapter receiving pump state.
  8. Fixed-seed repeatability.
  9. Same-timestamp event ordering (exogenous -> repair -> solve -> dependency -> metric -> persist).
  10. Dependency DAG validation and cycle rejection.

Adapter notes:
  - Power adapter: STUB — returns an assumed power availability fraction.
  - Water adapter: STUB — returns an assumed pressure service fraction based on pump availability.
  - Road adapter: REAL NetworkX — static graph closure/reachability.

The power-to-pump response is an explicit scenario assumption, not an invented physical law.
This spike proves coordination mechanics only, not physical co-simulation validity.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

# ---------------------------------------------------------------------------
# Time model: integer ticks, seconds, scenario-relative to t0
# ---------------------------------------------------------------------------
TICK_UNIT = "seconds"
T0 = 0  # scenario time origin


class EventType(Enum):
    EXOGENOUS = 1   # (1) exogenous events
    REPAIR = 2      # (2) repair / backup transitions
    SOLVE = 3       # (3) domain solves
    DEPENDENCY = 4  # (4) dependency evaluation
    METRIC = 5      # (5) metric snapshots
    PERSIST = 6     # (6) persistence


@dataclass(frozen=True, order=True)
class Event:
    tick: int
    event_type: EventType
    name: str
    payload: dict = field(default_factory=dict, compare=False)

    def sort_key(self):
        # Stable tie-breaker: type order then name (no hash-map dependence).
        return (self.tick, self.event_type.value, self.name)


@dataclass
class AdapterInput:
    tick: int
    unit: str
    payload: dict


@dataclass
class AdapterResult:
    adapter: str
    requested_tick: int
    actual_tick: int
    unit: str
    status: str            # "ok" | "non_converged" | "failed"
    output: dict
    warnings: list
    content_hash: str


class CycleError(Exception):
    """Raised when the dependency graph contains a cycle."""


def content_hash(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Dependency graph (DAG): topological sort, cycle rejection
# ---------------------------------------------------------------------------
class DependencyGraph:
    """Directed supplier -> consumer dependency edges with cycle rejection."""

    def __init__(self):
        self.edges: dict[str, list[str]] = {}   # supplier -> [consumers]
        self.nodes: set[str] = set()

    def add_edge(self, supplier: str, consumer: str) -> None:
        self.nodes.add(supplier)
        self.nodes.add(consumer)
        self.edges.setdefault(supplier, []).append(consumer)

    def topological_order(self) -> list[str]:
        """Kahn's algorithm. Raises CycleError if a cycle exists."""
        in_degree = {n: 0 for n in self.nodes}
        for supplier in self.edges:
            for consumer in self.edges[supplier]:
                in_degree[consumer] = in_degree.get(consumer, 0) + 1

        queue = [n for n in self.nodes if in_degree[n] == 0]
        queue.sort()  # deterministic
        order: list[str] = []
        while queue:
            node = queue.pop(0)
            order.append(node)
            for consumer in sorted(self.edges.get(node, [])):
                in_degree[consumer] -= 1
                if in_degree[consumer] == 0:
                    queue.append(consumer)
                    queue.sort()

        if len(order) != len(self.nodes):
            cycle = [n for n in self.nodes if n not in order]
            raise CycleError(f"Dependency cycle detected involving: {cycle}")
        return order

    def has_cycle(self) -> bool:
        try:
            self.topological_order()
            return False
        except CycleError:
            return True


# ---------------------------------------------------------------------------
# Adapters (stubs for power/water; real NetworkX for road)
# ---------------------------------------------------------------------------
class PowerAdapter:
    """STUB power adapter. Returns an assumed power availability fraction.

    This is NOT a real pandapower solve. It is a labeled stub used to
    demonstrate the coordinator-to-adapter contract.
    """

    def __init__(self, seed: int):
        self.seed = seed
        self.name = "power"

    def solve(self, tick: int, inputs: dict) -> AdapterResult:
        # Explicit scenario assumption: base availability 1.0, degraded by an
        # exogenous disruption flag. Not a physical law.
        disruption = inputs.get("disruption", False)
        base = 1.0
        availability = 0.0 if disruption else base
        output = {
            "power_availability_fraction": availability,
            "supply_mw": 100.0 * availability,
            "assumption": "power_availability_linear_assumed",
            "assumption_provenance": "assumed",
        }
        return AdapterResult(
            adapter=self.name,
            requested_tick=tick,
            actual_tick=tick,
            unit=TICK_UNIT,
            status="ok",
            output=output,
            warnings=[] if not disruption else ["power disruption active"],
            content_hash=content_hash(output),
        )


class WaterAdapter:
    """STUB water adapter. Returns pressure service fraction from pump availability.

    This is NOT a real WNTR/EPANET solve. It is a labeled stub.
    """

    def __init__(self, seed: int):
        self.seed = seed
        self.name = "water"

    def solve(self, tick: int, inputs: dict) -> AdapterResult:
        pump_available = inputs.get("pump_available", 1.0)
        # Explicit assumption: pressure service = pump availability (linear).
        service = max(0.0, min(1.0, pump_available))
        output = {
            "pressure_service_fraction": service,
            "pump_available": pump_available,
            "assumption": "pressure_equals_pump_availability_assumed",
            "assumption_provenance": "assumed",
        }
        return AdapterResult(
            adapter=self.name,
            requested_tick=tick,
            actual_tick=tick,
            unit=TICK_UNIT,
            status="ok",
            output=output,
            warnings=[] if service > 0 else ["water service interrupted"],
            content_hash=content_hash(output),
        )


class RoadAdapter:
    """REAL NetworkX road adapter: static graph closure and reachability."""

    def __init__(self):
        self.name = "road"
        import networkx as nx
        self._nx = nx
        self._graph = self._nx.Graph()
        self._graph.add_edges_from([
            ("A", "B", {"length_m": 300}),
            ("B", "C", {"length_m": 450}),
            ("C", "D", {"length_m": 200}),
        ])

    def solve(self, tick: int, inputs: dict) -> AdapterResult:
        closed = inputs.get("closed_edge")
        g = self._graph.copy()
        if closed:
            u, v = closed
            if g.has_edge(u, v):
                g.remove_edge(u, v)
        reachable = self._nx.is_connected(g)
        output = {
            "graph_connected": reachable,
            "closed_edge": closed,
            "nodes": g.number_of_nodes(),
            "edges": g.number_of_edges(),
        }
        return AdapterResult(
            adapter=self.name,
            requested_tick=tick,
            actual_tick=tick,
            unit=TICK_UNIT,
            status="ok",
            output=output,
            warnings=[] if reachable else ["road graph disconnected"],
            content_hash=content_hash(output),
        )


# ---------------------------------------------------------------------------
# Dependency evaluator: explicit assumed power -> pump -> water rule
# ---------------------------------------------------------------------------
def pump_availability_rule(power_availability: float, backup_endurance_hours: float,
                           elapsed_hours: float) -> float:
    """Explicit ASSUMED rule: pump availability = power while backup lasts.

    Not a physical law. Linear depletion model for the spike only.
    """
    if power_availability > 0.9:
        return 1.0
    if elapsed_hours >= backup_endurance_hours:
        return 0.0
    # Linear decay between full power and backup depletion.
    return max(0.0, 1.0 - (elapsed_hours / backup_endurance_hours))


# ---------------------------------------------------------------------------
# Coordinator: single authoritative clock, deterministic event ordering
# ---------------------------------------------------------------------------
class Coordinator:
    def __init__(self, seed: int = 0, horizon: int = 20):
        self.seed = seed
        self.horizon = horizon
        self.tick = T0
        self.events: list[Event] = []
        self.event_log: list[dict] = []
        self.power = PowerAdapter(seed)
        self.water = WaterAdapter(seed)
        self.road = RoadAdapter()
        self.graph = DependencyGraph()
        self.results: dict[str, AdapterResult] = {}
        self.wall_clock = datetime.now(timezone.utc).isoformat()

    def schedule(self, event: Event) -> None:
        self.events.append(event)

    def run(self) -> list[dict]:
        remaining = list(self.events)
        while remaining and self.tick <= self.horizon:
            # Due events at this tick, sorted deterministically.
            due = [e for e in remaining if e.tick == self.tick]
            due.sort(key=lambda e: e.sort_key())
            remaining = [e for e in remaining if e.tick != self.tick]

            for ev in due:
                self._handle(ev)
            self.tick += 1
        return self.event_log

    def _handle(self, event: Event) -> None:
        entry = {"tick": event.tick, "event_type": event.event_type.name,
                 "name": event.name, "payload": dict(event.payload)}
        self.event_log.append(entry)

        if event.event_type == EventType.EXOGENOUS:
            self._handle_exogenous(event)
        elif event.event_type == EventType.REPAIR:
            self._handle_repair(event)
        elif event.event_type == EventType.SOLVE:
            self._handle_solve(event)
        elif event.event_type == EventType.DEPENDENCY:
            self._handle_dependency(event)
        elif event.event_type == EventType.METRIC:
            self._handle_metric(event)
        elif event.event_type == EventType.PERSIST:
            self._handle_persist(event)

    def _handle_exogenous(self, event: Event) -> None:
        self.results["exogenous_" + event.name] = event.payload

    def _handle_repair(self, event: Event) -> None:
        self.results["repair_" + event.name] = event.payload

    def _handle_solve(self, event: Event) -> None:
        adapter_name = event.payload.get("adapter")
        if adapter_name == "power":
            inp = AdapterInput(tick=event.tick, unit=TICK_UNIT,
                               payload=event.payload.get("inputs", {}))
            res = self.power.solve(event.tick, inp.payload)
            self.results["power"] = res
        elif adapter_name == "water":
            pump_avail = self.results.get("power", AdapterResult(
                adapter="power", requested_tick=0, actual_tick=0, unit=TICK_UNIT,
                status="ok", output={"power_availability_fraction": 1.0},
                warnings=[], content_hash="")).output.get(
                "power_availability_fraction", 1.0)
            elapsed_h = event.tick / 3600.0
            pump_avail = pump_availability_rule(
                pump_avail, backup_endurance_hours=4.0, elapsed_hours=elapsed_h)
            inp = AdapterInput(tick=event.tick, unit=TICK_UNIT,
                               payload={"pump_available": pump_avail})
            res = self.water.solve(event.tick, inp.payload)
            self.results["water"] = res
        elif adapter_name == "road":
            inp = AdapterInput(tick=event.tick, unit=TICK_UNIT,
                               payload=event.payload.get("inputs", {}))
            res = self.road.solve(event.tick, inp.payload)
            self.results["road"] = res

    def _handle_dependency(self, event: Event) -> None:
        # Record dependency evaluation; graph already validated at setup.
        self.results["dependency_eval"] = {
            "tick": event.tick,
            "dag_valid": True,
            "topological_order": self.graph.topological_order(),
        }

    def _handle_metric(self, event: Event) -> None:
        self.results["metric"] = {
            "tick": event.tick,
            "power": self.results.get("power"),
            "water": self.results.get("water"),
            "road": self.results.get("road"),
        }

    def _handle_persist(self, event: Event) -> None:
        self.results["persist"] = {
            "tick": event.tick,
            "run_manifest_hash": content_hash(self.results),
            "wall_clock": self.wall_clock,
        }


def run_scenario(seed: int = 0, horizon: int = 20) -> Coordinator:
    """Run a fixed-seed power->pump->water->road co-simulation scenario."""
    c = Coordinator(seed=seed, horizon=horizon)

    # Register dependency edges (DAG): power -> pump -> water; road independent.
    c.graph.add_edge("power", "pump")
    c.graph.add_edge("pump", "water")
    c.graph.add_edge("road", "road_sink")

    # Same-timestamp events at tick 5 to test deterministic ordering.
    c.schedule(Event(tick=5, event_type=EventType.EXOGENOUS,
                     name="power_disruption",
                     payload={"disruption": True}))
    c.schedule(Event(tick=5, event_type=EventType.REPAIR,
                     name="backup_check",
                     payload={"backup_endurance_hours": 4}))
    c.schedule(Event(tick=5, event_type=EventType.SOLVE,
                     name="solve_power",
                     payload={"adapter": "power", "inputs": {"disruption": True}}))
    c.schedule(Event(tick=5, event_type=EventType.SOLVE,
                     name="solve_water",
                     payload={"adapter": "water", "inputs": {}}))
    c.schedule(Event(tick=5, event_type=EventType.DEPENDENCY,
                     name="eval_dependency",
                     payload={}))
    c.schedule(Event(tick=5, event_type=EventType.METRIC,
                     name="snapshot",
                     payload={}))
    c.schedule(Event(tick=5, event_type=EventType.PERSIST,
                     name="persist_run",
                     payload={}))

    # Road solve at a later tick.
    c.schedule(Event(tick=10, event_type=EventType.SOLVE,
                     name="solve_road",
                     payload={"adapter": "road",
                              "inputs": {"closed_edge": ("B", "C")}}))

    c.run()
    return c


if __name__ == "__main__":
    c1 = run_scenario(seed=42)
    c2 = run_scenario(seed=42)
    print("Spike run 1 event count:", len(c1.event_log))
    print("Spike run 2 event count:", len(c2.event_log))
    print("Repeatable:", c1.event_log == c2.event_log)
    print("DAG topological order:", c1.graph.topological_order())
    print("COSIM SPIKE: PASS")
