"""Typed network topology with endpoint validation.

Design rules (architecture/data_model.md):

* Typed nodes and edges with endpoint validation.
* Directionality where appropriate (directed vs undirected edges).
* Network/domain membership tracked per node and edge.
* Domain physical edges are distinct from cross-sector dependencies
  (see domain/dependency.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class TopologyDomain(str, Enum):
    POWER = "power"
    WATER = "water"
    TRANSPORT = "transport"
    FACILITY = "facility"


class TopologyNodeType(str, Enum):
    BUS = "bus"
    SUBSTATION = "substation"
    JUNCTION = "junction"
    RESERVOIR = "reservoir"
    TANK = "tank"
    ROAD_NODE = "road_node"
    ROAD_INTERSECTION = "road_intersection"
    FACILITY_NODE = "facility_node"
    DEPOT = "depot"


class EdgeDirection(str, Enum):
    DIRECTED = "directed"
    UNDIRECTED = "undirected"


@dataclass(frozen=True)
class TopologyNode:
    node_id: str
    domain: TopologyDomain
    node_type: TopologyNodeType
    label: str
    asset_id: Optional[str] = None  # links to domain.Asset when present

    def __post_init__(self) -> None:
        if not self.node_id or not self.node_id.strip():
            raise ValueError("node_id must be non-empty")
        if not self.label or not self.label.strip():
            raise ValueError("label must be non-empty")


@dataclass(frozen=True)
class TopologyEdge:
    edge_id: str
    from_node_id: str
    to_node_id: str
    edge_type: str  # e.g. "feeder", "pipe", "road_link"
    direction: EdgeDirection = EdgeDirection.DIRECTED
    domain: Optional[TopologyDomain] = None

    def __post_init__(self) -> None:
        if not self.edge_id or not self.edge_id.strip():
            raise ValueError("edge_id must be non-empty")
        if not self.from_node_id or not self.from_node_id.strip():
            raise ValueError("from_node_id must be non-empty")
        if not self.to_node_id or not self.to_node_id.strip():
            raise ValueError("to_node_id must be non-empty")


class Topology:
    """A named, directed-or-undirected graph of typed nodes and edges.

    Endpoints of every edge must reference nodes already present in the
    topology (endpoint validation).
    """

    def __init__(self, name: str) -> None:
        if not name or not name.strip():
            raise ValueError("topology name must be non-empty")
        self.name = name
        self._nodes: dict[str, TopologyNode] = {}
        self._edges: dict[str, TopologyEdge] = {}

    def add_node(self, node: TopologyNode) -> None:
        if node.node_id in self._nodes:
            raise ValueError(f"node {node.node_id!r} already exists")
        self._nodes[node.node_id] = node

    def add_edge(self, edge: TopologyEdge) -> None:
        if edge.edge_id in self._edges:
            raise ValueError(f"edge {edge.edge_id!r} already exists")
        if edge.from_node_id not in self._nodes:
            raise ValueError(
                f"edge {edge.edge_id!r} references unknown from_node "
                f"{edge.from_node_id!r}"
            )
        if edge.to_node_id not in self._nodes:
            raise ValueError(
                f"edge {edge.edge_id!r} references unknown to_node "
                f"{edge.to_node_id!r}"
            )
        self._edges[edge.edge_id] = edge

    def get_node(self, node_id: str) -> Optional[TopologyNode]:
        return self._nodes.get(node_id)

    def get_edge(self, edge_id: str) -> Optional[TopologyEdge]:
        return self._edges.get(edge_id)

    def nodes(self) -> list[TopologyNode]:
        return list(self._nodes.values())

    def edges(self) -> list[TopologyEdge]:
        return list(self._edges.values())

    def incident_edges(self, node_id: str) -> list[TopologyEdge]:
        return [
            e
            for e in self._edges.values()
            if e.from_node_id == node_id or e.to_node_id == node_id
        ]

    def node_count(self) -> int:
        return len(self._nodes)

    def edge_count(self) -> int:
        return len(self._edges)
