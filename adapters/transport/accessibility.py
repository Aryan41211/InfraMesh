"""Transport accessibility and fragmentation assessment.

Provides a structured, numerically-grounded assessment of a NetworkX road
graph:

* Connected-component analysis: number of components, largest component
  size and fraction (network fragmentation).
* Critical-facility accessibility: which critical facilities are reachable
  from the largest connected component, within a configurable travel-time
  threshold.
* Segment-closure impact: removing road segments and reporting newly
  isolated nodes plus the accessibility degradation (share of segments in
  the largest component lost to closure).
* Shortest-path travel times computed from edge ``length_m`` and an
  assumed travel speed, or from an explicit ``travel_time_s`` edge
  attribute where present.

Travel time defaults to ``length_m / speed_mps`` (speed in m/s). All
times are in seconds. The analysis treats the road graph as undirected:
a closed segment removes connectivity in both directions, consistent with
the bridge/tunnel/grade-separation rule (ADR-007/012) that the adapter
already enforces.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import networkx as nx


def _edge_travel_time_s(edge_data: dict, speed_mps: float) -> float:
    """Return the travel time for an edge in seconds.

    Uses the explicit ``travel_time_s`` attribute if present and positive;
    otherwise computes ``length_m / speed_mps``. Falls back to 1.0 s if no
    usable length is available (avoids division by zero).
    """
    explicit = edge_data.get("travel_time_s")
    if explicit is not None and float(explicit) > 0:
        return float(explicit)
    length_m = edge_data.get("length_m")
    if length_m is not None and float(length_m) > 0 and speed_mps > 0:
        return float(length_m) / float(speed_mps)
    return 1.0


@dataclass
class TransportAccessibility:
    """Structured assessment of transport network accessibility.

    Attributes:
        total_nodes: number of road nodes in the graph.
        total_segments: number of road segments (edges) in the graph.
        connected_components: number of weakly connected components.
        largest_component_size: number of nodes in the largest component.
        largest_component_fraction: largest component size / total nodes.
        critical_facilities: node ids designated as critical facilities.
        critical_reachable: critical facilities reachable from the largest
            component within the threshold.
        critical_reachability_fraction: critical_reachable / len(critical).
        reachability_threshold_s: travel-time threshold used for reachability.
        unreachable_critical: critical facilities not reachable within the
            threshold.
        segment_closures: segment ids closed for the closure analysis.
        isolated_nodes_after_closure: nodes isolated after applying closures.
        accessibility_degradation: fraction of largest-component segments
            removed by closure (0.0 = none, 1.0 = largest component fully
            fragmented).
        average_shortest_path_s: mean shortest-path travel time between all
            pairs within the largest component, or None if < 2 nodes.
    """

    total_nodes: int = 0
    total_segments: int = 0
    connected_components: int = 0
    largest_component_size: int = 0
    largest_component_fraction: float = 0.0

    critical_facilities: list[str] = field(default_factory=list)
    critical_reachable: int = 0
    critical_reachability_fraction: float = 0.0
    reachability_threshold_s: float = 900.0
    unreachable_critical: list[str] = field(default_factory=list)

    segment_closures: list[str] = field(default_factory=list)
    isolated_nodes_after_closure: list[str] = field(default_factory=list)
    accessibility_degradation: float = 0.0

    average_shortest_path_s: Optional[float] = None


def assess_accessibility(
    road_graph: nx.Graph,
    critical_facilities: Optional[list[str]] = None,
    closed_segments: Optional[list[tuple]] = None,
    reachability_threshold_s: float = 900.0,
    speed_mps: float = 1.0,
) -> TransportAccessibility:
    """Assess road-network accessibility and fragmentation.

    Args:
        road_graph: NetworkX Graph (undirected) of road nodes/segments.
        critical_facilities: node ids treated as critical facilities.
        closed_segments: edges (u, v) to close for the closure analysis.
        reachability_threshold_s: travel-time threshold (s) for a critical
            facility to count as reachable.
        speed_mps: assumed travel speed in m/s when ``travel_time_s`` is
            not stored on an edge.

    Returns:
        A :class:`TransportAccessibility` with component, reachability and
        closure-impact findings.
    """
    assessment = TransportAccessibility(
        reachability_threshold_s=reachability_threshold_s
    )

    graph = road_graph
    if not isinstance(graph, nx.Graph):
        graph = nx.Graph(graph)

    assessment.total_nodes = int(graph.number_of_nodes())
    assessment.total_segments = int(graph.number_of_edges())

    if assessment.total_nodes == 0:
        return assessment

    # --- Connected components / fragmentation --------------------------
    components = list(nx.connected_components(graph))
    assessment.connected_components = len(components)
    largest = max(components, key=len)
    assessment.largest_component_size = len(largest)
    assessment.largest_component_fraction = (
        len(largest) / assessment.total_nodes
    )

    largest_subgraph = graph.subgraph(largest)

    # --- Critical-facility reachability --------------------------------
    crit = critical_facilities or []
    assessment.critical_facilities = [str(c) for c in crit]
    if crit:

        def weight(u, v, d):
            return _edge_travel_time_s(d, speed_mps)

        reachable = 0
        unreachable: list[str] = []
        for facility in crit:
            facility = str(facility)
            if facility not in graph:
                unreachable.append(facility)
                continue
            if facility in largest:
                # Facility is inside the largest component: reachable from
                # the component itself at effectively zero extra travel.
                reachable += 1
                continue
            # Facility outside the largest component: shortest travel time
            # from the facility to any largest-component node (graph is
            # undirected, so distance is symmetric).
            best_time: Optional[float] = None
            try:
                dist_from_facility = nx.single_source_dijkstra_path_length(
                    graph, facility, weight=weight
                )
                candidates = [
                    dist_from_facility[n] for n in largest if n in dist_from_facility
                ]
                if candidates:
                    best_time = min(candidates)
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                best_time = None

            if best_time is not None and best_time <= reachability_threshold_s:
                reachable += 1
            else:
                unreachable.append(facility)
        assessment.critical_reachable = reachable
        assessment.critical_reachability_fraction = reachable / len(crit)
        assessment.unreachable_critical = sorted(unreachable)

    # --- Average shortest path within largest component ----------------
    if len(largest) >= 2:

        def weight(u, v, d):
            return _edge_travel_time_s(d, speed_mps)

        try:
            all_lengths = nx.all_pairs_dijkstra_path_length(
                largest_subgraph, weight=weight
            )
            nonzero = []
            for _, lengths in all_lengths:
                nonzero.extend(v for v in lengths.values() if v > 0)
            if nonzero:
                assessment.average_shortest_path_s = sum(nonzero) / len(nonzero)
        except nx.NetworkXError:
            pass

    # --- Segment-closure impact ----------------------------------------
    closures = closed_segments or []
    assessment.segment_closures = [str(c) for c in closures]
    if closures:
        largest_edges = {
            tuple(sorted(e)) for e in largest_subgraph.edges()
        }
        closed_in_largest = [
            (u, v)
            for u, v in closures
            if tuple(sorted((u, v))) in largest_edges
        ]
        graph_after = graph.copy()
        for u, v in closed_in_largest:
            if graph_after.has_edge(u, v):
                graph_after.remove_edge(u, v)

        components_after = list(nx.connected_components(graph_after))
        largest_after = (
            max(components_after, key=len) if components_after else set()
        )
        # Nodes that were in the original largest component but are no
        # longer part of the new largest component.
        isolated_nodes = set(largest) - largest_after
        assessment.isolated_nodes_after_closure = sorted(
            str(n) for n in isolated_nodes
        )
        if len(largest_edges) > 0:
            assessment.accessibility_degradation = len(
                closed_in_largest
            ) / len(largest_edges)

    return assessment
