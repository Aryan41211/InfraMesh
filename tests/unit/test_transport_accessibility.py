"""Tests for adapters/transport/accessibility.py.

Covers connected-component fragmentation, critical-facility reachability,
shortest-path travel times and segment-closure impact on a synthetic road
graph. These are deterministic, solver-independent unit tests.
"""

from __future__ import annotations

import networkx as nx
import pytest

from inframesh.adapters.transport.accessibility import (
    TransportAccessibility,
    assess_accessibility,
)
from inframesh.adapters.transport.transport_adapter import TransportAdapter


def _chain_graph() -> nx.Graph:
    """5-node line graph a-b-c-d-e, each edge 100 m, speed 1 m/s."""
    g = nx.Graph()
    for u, v in [("a", "b"), ("b", "c"), ("c", "d"), ("d", "e")]:
        g.add_edge(u, v, length_m=100.0)
    return g


def test_assess_accessibility_basic():
    """Connected graph: one component, all reachable, no degradation."""
    g = _chain_graph()
    a = assess_accessibility(g, critical_facilities=["e"], speed_mps=1.0)

    assert a.total_nodes == 5
    assert a.total_segments == 4
    assert a.connected_components == 1
    assert a.largest_component_size == 5
    assert a.largest_component_fraction == pytest.approx(1.0)
    assert a.critical_reachable == 1
    assert a.critical_reachability_fraction == pytest.approx(1.0)
    assert a.unreachable_critical == []
    assert a.isolated_nodes_after_closure == []
    assert a.accessibility_degradation == 0.0


def test_assess_accessibility_fragmentation():
    """Disconnected graph: two components, largest fraction 3/5."""
    g = nx.Graph()
    g.add_edge("a", "b", length_m=100.0)
    g.add_edge("b", "c", length_m=100.0)
    g.add_edge("d", "e", length_m=100.0)
    a = assess_accessibility(g, speed_mps=1.0)

    assert a.connected_components == 2
    assert a.largest_component_size == 3
    assert a.largest_component_fraction == pytest.approx(0.6)


def test_critical_facility_outside_largest_component_unreachable():
    """A facility in a small component is not reachable within threshold."""
    g = _chain_graph()
    # "f" is isolated, so it cannot be reached from the largest component.
    g.add_node("f")
    a = assess_accessibility(
        g, critical_facilities=["f"], reachability_threshold_s=1000.0,
        speed_mps=1.0,
    )
    assert a.critical_reachable == 0
    assert a.critical_reachability_fraction == pytest.approx(0.0)
    assert a.unreachable_critical == ["f"]


def test_critical_reachability_within_threshold():
    """Facility at travel time 300 s is reachable with threshold 900 s."""
    g = _chain_graph()  # a-b-c-d-e, each 100 m @ 1 m/s = 100 s per edge
    # Facility "e" is 4 edges from "a" = 400 s <= 900 s.
    a = assess_accessibility(
        g, critical_facilities=["e"], reachability_threshold_s=900.0,
        speed_mps=1.0,
    )
    assert a.critical_reachable == 1


def test_segment_closure_isolates_nodes():
    """Closing the bridge segment isolates nodes beyond it."""
    g = _chain_graph()
    # Closing b-c separates {a,b} from {c,d,e}; largest becomes {c,d,e},
    # so a and b are isolated from the new largest component.
    a = assess_accessibility(
        g, closed_segments=[("b", "c")], speed_mps=1.0,
    )
    assert "a" in a.isolated_nodes_after_closure
    assert "b" in a.isolated_nodes_after_closure
    # 1 of 4 largest edges closed → degradation 0.25.
    assert a.accessibility_degradation == pytest.approx(0.25)


def test_empty_graph():
    """Empty graph yields zeroed assessment without error."""
    g = nx.Graph()
    a = assess_accessibility(g, speed_mps=1.0)

    assert a.total_nodes == 0
    assert a.total_segments == 0
    assert a.connected_components == 0
    assert a.largest_component_size == 0
    assert a.largest_component_fraction == 0.0
    assert a.average_shortest_path_s is None


def test_single_node_graph():
    """Single node: one component, no paths, no degradation."""
    g = nx.Graph()
    g.add_node("solo")
    a = assess_accessibility(g, critical_facilities=["solo"], speed_mps=1.0)

    assert a.connected_components == 1
    assert a.largest_component_size == 1
    assert a.critical_reachable == 1
    assert a.critical_reachability_fraction == pytest.approx(1.0)
    assert a.average_shortest_path_s is None


def test_average_shortest_path_line_graph():
    """Line graph mean shortest path excludes self-distances."""
    g = _chain_graph()  # 5 nodes in a line, 100 s per edge
    a = assess_accessibility(g, speed_mps=1.0)
    # Pairwise distances: adjacent 100 (4 pairs), 2-hop 200 (3 pairs),
    # 3-hop 300 (2 pairs), 4-hop 400 (1 pair), each direction counted.
    # Sum over all ordered nonzero pairs:
    # 2*(100*4 + 200*3 + 300*2 + 400*1) = 2*(400+600+600+400)=4000
    # Count = 2*(4+3+2+1)=20 → mean = 200.0
    assert a.average_shortest_path_s == pytest.approx(200.0)


def test_explicit_travel_time_attribute():
    """travel_time_s edge attribute overrides length_m/speed in path length."""
    # Two-node component with an explicit 500 s travel time (length_m would
    # give 100 s @ 1 m/s). Average shortest path within the component must
    # reflect the explicit 500 s.
    g = nx.Graph()
    g.add_edge("a", "b", travel_time_s=500.0, length_m=100.0)
    a = assess_accessibility(g, speed_mps=1.0)

    assert a.connected_components == 1
    assert a.largest_component_size == 2
    assert a.average_shortest_path_s == pytest.approx(500.0)

    # A critical facility in the largest component is reachable; one in a
    # separate small component is not. Make sizes unequal so it is
    # deterministic: {a,x,y} is largest (size 3), {b,c} holds "b" (size 2).
    g2 = nx.Graph()
    g2.add_edge("a", "x", length_m=50.0)
    g2.add_edge("x", "y", length_m=50.0)      # largest component, size 3
    g2.add_edge("b", "c", travel_time_s=500.0)  # separate component, size 2
    a2 = assess_accessibility(
        g2, critical_facilities=["b"], reachability_threshold_s=300.0,
        speed_mps=1.0,
    )
    assert a2.largest_component_size == 3
    assert a2.critical_reachable == 0
    assert a2.critical_reachability_fraction == pytest.approx(0.0)
    assert a2.unreachable_critical == ["b"]


def test_transport_accessibility_defaults():
    """Dataclass defaults are sensible."""
    a = TransportAccessibility()
    assert a.total_nodes == 0
    assert a.largest_component_fraction == 0.0
    assert a.reachability_threshold_s == 900.0
    assert a.accessibility_degradation == 0.0
    assert a.average_shortest_path_s is None


# ---------------------------------------------------------------------------
# TransportAdapter.run_accessibility integration
# ---------------------------------------------------------------------------


def test_run_accessibility_runs_and_stores_results():
    """run_accessibility runs assess_accessibility and stores the result."""
    adapter = TransportAdapter()
    g = nx.Graph()
    for u, v in [("a", "b"), ("b", "c"), ("c", "d"), ("d", "e")]:
        g.add_edge(u, v, length_m=100.0)

    assessment = adapter.run_accessibility(
        g,
        critical_facilities=["e"],
        reachability_threshold_s=900.0,
        speed_mps=1.0,
    )

    assert assessment is adapter.get_accessibility_assessment()
    assert assessment.total_nodes == 5
    assert assessment.total_segments == 4
    assert assessment.connected_components == 1
    assert assessment.largest_component_fraction == pytest.approx(1.0)
    assert assessment.critical_reachable == 1
    assert assessment.critical_reachability_fraction == pytest.approx(1.0)
    assert assessment.average_shortest_path_s == pytest.approx(200.0)


def test_get_accessibility_assessment_returns_none_before_run():
    """get_accessibility_assessment returns None before run_accessibility."""
    adapter = TransportAdapter()
    assert adapter.get_accessibility_assessment() is None


def test_run_accessibility_stores_assessment_on_adapter():
    """run_accessibility stores the assessment accessible via the adapter."""
    adapter = TransportAdapter()
    g = nx.Graph()
    g.add_edge("a", "b", length_m=100.0)
    g.add_edge("b", "c", length_m=100.0)

    assessment = adapter.run_accessibility(g, speed_mps=1.0)

    assert adapter._last_graph is g
    assert adapter._last_assessment is not None
    assert assessment.largest_component_size == 3
    assert assessment.largest_component_fraction == pytest.approx(1.0)


