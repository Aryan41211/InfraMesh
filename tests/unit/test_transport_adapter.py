"""Tests for adapters/transport/transport_adapter.py.

These tests verify the transport adapter contract using synthetic fixture
data and NetworkX road graphs. They validate:

* Synthetic build composition (2 road nodes, 1 road segment)
* Service port creation with correct units and directions
* Dependency creation with ASSUMED provenance
* NetworkX road graph mapping (nodes -> road_node, edges -> road_segment)
* Topology validation (no false road intersections - ADR-007/012)
* Adapter validation (P2 gate)
* Config hash determinism
"""

from __future__ import annotations

import pytest

import networkx as nx

from inframesh.adapters.transport import TransportAdapter, TransportAdapterConfig
from inframesh.adapters.transport.transport_adapter import NETWORKX_AVAILABLE
from inframesh.domain.asset import AssetDomain, AssetType
from inframesh.domain.port import PortDirection
from inframesh.domain.provenance import Provenance
from inframesh.domain.topology import TopologyDomain
from inframesh.domain.units import SECOND, UNITLESS


# ---------------------------------------------------------------------------
# Build from synthetic (no NetworkX required)
# ---------------------------------------------------------------------------


def test_build_from_synthetic_creates_expected_composition():
    """Synthetic build produces the documented transport network composition."""
    adapter = TransportAdapter()
    result = adapter.build()

    assert result.status == "ready"
    assert len(result.assets) == 3

    road_nodes = [a for a in result.assets if a.asset_type == AssetType.ROAD_NODE]
    road_segments = [
        a for a in result.assets if a.asset_type == AssetType.ROAD_SEGMENT
    ]

    assert len(road_nodes) == 2
    assert len(road_segments) == 1

    # All assets are in the transport domain
    assert all(a.domain == AssetDomain.TRANSPORT for a in result.assets)

    # Topology: 2 nodes, 1 edge
    assert result.topology is not None
    assert result.topology.node_count() == 2
    assert result.topology.edge_count() == 1


def test_build_from_synthetic_creates_service_ports():
    """Synthetic build creates service ports with correct units/directions."""
    adapter = TransportAdapter()
    result = adapter.build()

    assert len(result.ports) == 4

    # All ports are PROVIDES
    assert all(p.direction == PortDirection.PROVIDES for p in result.ports)

    # Two road_connected ports (UNITLESS), one accessibility_ratio (UNITLESS), one travel_time_s (SECOND)
    road_connected = [
        p for p in result.ports if p.service_type == "road_connected"
    ]
    accessibility = [
        p for p in result.ports if p.service_type == "accessibility_ratio"
    ]
    travel_time = [p for p in result.ports if p.service_type == "travel_time_s"]
    assert len(road_connected) == 2
    assert len(accessibility) == 1
    assert len(travel_time) == 1

    assert all(p.unit == UNITLESS for p in road_connected)
    assert all(p.unit == UNITLESS for p in accessibility)
    assert all(p.unit == SECOND for p in travel_time)


def test_build_from_synthetic_creates_assumed_dependencies():
    """Synthetic build creates two ASSUMED dependencies (nodes -> segment)."""
    adapter = TransportAdapter()
    result = adapter.build()

    assert len(result.dependencies) == 2
    for dep in result.dependencies:
        assert dep.provenance == Provenance.ASSUMED
        assert dep.service_type == "accessibility"
        assert dep.unit == UNITLESS
        assert dep.restore_threshold >= dep.fail_threshold


def test_build_from_synthetic_deterministic():
    """Two synthetic builds produce identical assets/ports/dependencies."""
    adapter1 = TransportAdapter()
    adapter2 = TransportAdapter()
    r1 = adapter1.build()
    r2 = adapter2.build()

    assert [a.label for a in r1.assets] == [a.label for a in r2.assets]
    assert [p.port_id.value for p in r1.ports] == [p.port_id.value for p in r2.ports]
    assert [d.dependency_id.value for d in r1.dependencies] == [
        d.dependency_id.value for d in r2.dependencies
    ]


# ---------------------------------------------------------------------------
# Build from NetworkX road graph
# ---------------------------------------------------------------------------


def test_build_from_networkx_simple_graph():
    """Build from a simple NetworkX Graph creates correct assets."""
    G = nx.Graph()
    G.add_node("A", label="Node A", lat=18.5, lon=73.8)
    G.add_node("B", label="Node B", lat=18.6, lon=73.9)
    G.add_edge("A", "B", name="Road AB", length_m=500.0, width_m=7.0)

    adapter = TransportAdapter()
    result = adapter.build(G)

    assert result.status == "ready"
    assert len(result.assets) == 3  # 2 road nodes + 1 road segment

    road_nodes = [a for a in result.assets if a.asset_type == AssetType.ROAD_NODE]
    road_segments = [
        a for a in result.assets if a.asset_type == AssetType.ROAD_SEGMENT
    ]
    assert len(road_nodes) == 2
    assert len(road_segments) == 1

    # Road nodes carry lat/lon properties
    for node in road_nodes:
        assert "latitude" in node.properties
        assert "longitude" in node.properties
        assert isinstance(node.properties["latitude"], float)
        assert isinstance(node.properties["longitude"], float)

    # Road segment carries length/width properties
    for seg in road_segments:
        assert "length_m" in seg.properties
        assert "width_m" in seg.properties

    # Topology: 2 nodes, 1 edge
    assert result.topology is not None
    assert result.topology.node_count() == 2
    assert result.topology.edge_count() == 1


def test_build_from_networkx_invalid_type_raises():
    """Build with non-NetworkX graph raises AdapterValidationError."""
    from inframesh.adapters.base import AdapterValidationError

    adapter = TransportAdapter()
    with pytest.raises(AdapterValidationError, match="Expected NetworkX"):
        adapter.build("not_a_graph")


# ---------------------------------------------------------------------------
# Adapter validation (P2 gate)
# ---------------------------------------------------------------------------


def test_validate_passes_for_synthetic_build():
    """validate() passes after a successful synthetic build."""
    adapter = TransportAdapter()
    adapter.build()
    assert adapter.validate() is True
    assert adapter.status == "validated"


def test_validate_raises_without_build():
    """validate() raises AdapterValidationError if build() not called."""
    from inframesh.adapters.base import AdapterValidationError

    adapter = TransportAdapter()
    with pytest.raises(AdapterValidationError, match="has not been built"):
        adapter.validate()


def test_validate_detects_false_intersection():
    """Topology.add_edge() rejects edges referencing unknown nodes (no false intersections)."""
    adapter = TransportAdapter()
    adapter.build(None)

    # Attempting to add an edge with an unknown endpoint raises ValueError
    from inframesh.domain.topology import TopologyEdge, EdgeDirection

    bad_edge = TopologyEdge(
        edge_id="topo:transport:bad_edge",
        from_node_id="topo:transport:node_1",
        to_node_id="topo:transport:nonexistent",
        edge_type="road_link",
        direction=EdgeDirection.UNDIRECTED,
        domain=TopologyDomain.TRANSPORT,
    )
    with pytest.raises(ValueError, match="unknown to_node"):
        adapter._last_result.topology.add_edge(bad_edge)


def test_config_hash_deterministic():
    """config_hash() is deterministic for identical config."""
    adapter1 = TransportAdapter(
        TransportAdapterConfig(macro_step_seconds=300)
    )
    adapter2 = TransportAdapter(
        TransportAdapterConfig(macro_step_seconds=300)
    )
    h1 = adapter1.config_hash()
    h2 = adapter2.config_hash()
    assert h1 == h2
    assert len(h1) == 64  # SHA-256 hex


def test_config_hash_changes_with_config():
    """Different configs produce different config hashes."""
    adapter1 = TransportAdapter(
        TransportAdapterConfig(macro_step_seconds=300)
    )
    adapter2 = TransportAdapter(
        TransportAdapterConfig(macro_step_seconds=600)
    )
    assert adapter1.config_hash() != adapter2.config_hash()


# ---------------------------------------------------------------------------
# NetworkX availability
# ---------------------------------------------------------------------------


def test_networkx_available_flag():
    """NETWORKX_AVAILABLE reflects the environment (True here)."""
    assert NETWORKX_AVAILABLE is True


# ---------------------------------------------------------------------------
# Property schema validation via canonical Asset
# ---------------------------------------------------------------------------


def test_road_node_properties_match_schema():
    """Road node assets carry latitude and longitude as float properties."""
    G = nx.Graph()
    G.add_node("A", label="Node A", lat=18.5, lon=73.8)
    G.add_node("B", label="Node B", lat=18.6, lon=73.9)
    G.add_edge("A", "B", name="Road AB", length_m=500.0, width_m=7.0)

    adapter = TransportAdapter()
    result = adapter.build(G)
    road_nodes = [a for a in result.assets if a.asset_type == AssetType.ROAD_NODE]
    assert len(road_nodes) == 2
    for node in road_nodes:
        assert "latitude" in node.properties
        assert "longitude" in node.properties
        assert isinstance(node.properties["latitude"], float)
        assert isinstance(node.properties["longitude"], float)


def test_road_segment_properties_match_schema():
    """Road segment assets carry length_m and width_m as float properties."""
    adapter = TransportAdapter()
    result = adapter.build()
    segments = [a for a in result.assets if a.asset_type == AssetType.ROAD_SEGMENT]
    assert len(segments) == 1
    assert "length_m" in segments[0].properties
    assert "width_m" in segments[0].properties
    assert isinstance(segments[0].properties["length_m"], float)
    assert isinstance(segments[0].properties["width_m"], float)
