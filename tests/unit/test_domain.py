"""Tests for the canonical domain model (domain/).

Covers: assets, service ports, topology, dependencies, DAG validation,
units, provenance, serialization/content hashing and synthetic fixtures.
"""

import pytest

from inframesh.domain.asset import Asset, AssetDomain, AssetType
from inframesh.domain.dependency import Dependency
from inframesh.domain.fixtures import build_synthetic_district
from inframesh.domain.graph import CycleError, DependencyGraph
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import PortDirection, ServicePort
from inframesh.domain.provenance import Provenance
from inframesh.domain.serialization import canonical_dump, content_hash
from inframesh.domain.topology import (
    EdgeDirection,
    Topology,
    TopologyDomain,
    TopologyEdge,
    TopologyNode,
    TopologyNodeType,
)
from inframesh.domain.units import (
    KILOWATT,
    KILOPASCAL,
    MEGAWATT,
    Quantity,
)


# ---------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------


def test_compatible_unit_conversion():
    q = Quantity(2.0, MEGAWATT, "instantaneous")
    assert q.convert_to(KILOWATT).value == 2000.0


def test_incompatible_unit_conversion_raises():
    q = Quantity(100.0, KILOWATT, "instantaneous")
    with pytest.raises(ValueError, match="incompatible dimensions"):
        q.convert_to(KILOPASCAL)


def test_incompatible_unit_addition_raises():
    q1 = Quantity(100.0, KILOWATT, "instantaneous")
    q2 = Quantity(50.0, KILOPASCAL, "instantaneous")
    with pytest.raises(ValueError, match="incompatible dimensions"):
        q1 + q2


def test_invalid_temporal_support_raises():
    with pytest.raises(ValueError, match="temporal_support"):
        Quantity(1.0, KILOWATT, "bad_support")


# ---------------------------------------------------------------------------
# Assets
# ---------------------------------------------------------------------------


def test_valid_asset():
    a = Asset(
        asset_id=AssetId.generate(),
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        provenance=Provenance.BENCHMARK,
        confidence=0.9,
    )
    assert a.domain == AssetDomain.POWER
    assert a.asset_type == AssetType.BUS
    assert a.confidence == 0.9


def test_asset_missing_label_raises():
    with pytest.raises(ValueError, match="label must be non-empty"):
        Asset(
            asset_id=AssetId.generate(),
            domain=AssetDomain.POWER,
            asset_type=AssetType.BUS,
            label="",
        )


def test_asset_invalid_type_for_domain_raises():
    with pytest.raises(ValueError, match="not valid for domain"):
        Asset(
            asset_id=AssetId.generate(),
            domain=AssetDomain.POWER,
            asset_type=AssetType.JUNCTION,  # water type in power domain
            label="bad",
        )


def test_asset_confidence_out_of_range_raises():
    with pytest.raises(ValueError, match="confidence must be in"):
        Asset(
            asset_id=AssetId.generate(),
            domain=AssetDomain.POWER,
            asset_type=AssetType.BUS,
            label="bus",
            confidence=1.5,
        )


# ---------------------------------------------------------------------------
# Service ports
# ---------------------------------------------------------------------------


def test_valid_service_port():
    aid = AssetId.generate()
    port = ServicePort(
        port_id=PortId.generate(aid, "power_available"),
        asset_id=aid,
        direction=PortDirection.PROVIDES,
        service_type="power",
        unit=KILOWATT,
        availability=1.0,
    )
    assert port.direction == PortDirection.PROVIDES
    assert port.unit.symbol == "kW"


def test_port_incompatible_nominal_raises():
    aid = AssetId.generate()
    with pytest.raises(ValueError, match="incompatible"):
        ServicePort(
            port_id=PortId.generate(aid, "p"),
            asset_id=aid,
            direction=PortDirection.PROVIDES,
            service_type="power",
            unit=KILOWATT,
            nominal=Quantity(50.0, KILOPASCAL, "instantaneous"),  # pressure on power port
        )


def test_port_availability_out_of_range_raises():
    aid = AssetId.generate()
    with pytest.raises(ValueError, match="availability must be in"):
        ServicePort(
            port_id=PortId.generate(aid, "p"),
            asset_id=aid,
            direction=PortDirection.PROVIDES,
            service_type="power",
            unit=KILOWATT,
            availability=1.5,
        )


# ---------------------------------------------------------------------------
# Topology
# ---------------------------------------------------------------------------


def test_valid_topology():
    topo = Topology("district")
    topo.add_node(
        TopologyNode(
            node_id="n1",
            domain=TopologyDomain.POWER,
            node_type=TopologyNodeType.BUS,
            label="bus 1",
        )
    )
    topo.add_node(
        TopologyNode(
            node_id="n2",
            domain=TopologyDomain.POWER,
            node_type=TopologyNodeType.BUS,
            label="bus 2",
        )
    )
    topo.add_edge(
        TopologyEdge(
            edge_id="e1",
            from_node_id="n1",
            to_node_id="n2",
            edge_type="feeder",
            direction=EdgeDirection.UNDIRECTED,
        )
    )
    assert topo.node_count() == 2
    assert topo.edge_count() == 1


def test_topology_unknown_edge_endpoint_raises():
    topo = Topology("district")
    topo.add_node(
        TopologyNode(
            node_id="n1",
            domain=TopologyDomain.POWER,
            node_type=TopologyNodeType.BUS,
            label="bus 1",
        )
    )
    with pytest.raises(ValueError, match="unknown to_node"):
        topo.add_edge(
            TopologyEdge(
                edge_id="e1",
                from_node_id="n1",
                to_node_id="missing",
                edge_type="feeder",
            )
        )


def test_topology_duplicate_node_raises():
    topo = Topology("district")
    topo.add_node(
        TopologyNode(
            node_id="n1",
            domain=TopologyDomain.POWER,
            node_type=TopologyNodeType.BUS,
            label="bus 1",
        )
    )
    with pytest.raises(ValueError, match="already exists"):
        topo.add_node(
            TopologyNode(
                node_id="n1",
                domain=TopologyDomain.POWER,
                node_type=TopologyNodeType.BUS,
                label="bus 1 dup",
            )
        )


# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------


def test_valid_dependency():
    sup = AssetId.generate()
    con = AssetId.generate()
    dep = Dependency(
        dependency_id=DependencyId.generate(),
        supplier_asset_id=sup,
        consumer_asset_id=con,
        supplier_port_id=PortId.generate(sup, "p1"),
        consumer_port_id=PortId.generate(con, "p2"),
        service_type="power",
        unit=KILOWATT,
        fail_threshold=0.2,
        restore_threshold=0.5,
        provenance=Provenance.ASSUMED,
    )
    assert dep.is_assumed is True


def test_dependency_restore_below_fail_raises():
    sup = AssetId.generate()
    con = AssetId.generate()
    with pytest.raises(ValueError, match="restore_threshold must be >="):
        Dependency(
            dependency_id=DependencyId.generate(),
            supplier_asset_id=sup,
            consumer_asset_id=con,
            supplier_port_id=PortId.generate(sup, "p1"),
            consumer_port_id=PortId.generate(con, "p2"),
            service_type="power",
            unit=KILOWATT,
            fail_threshold=0.8,
            restore_threshold=0.2,
        )


# ---------------------------------------------------------------------------
# DAG validation
# ---------------------------------------------------------------------------


def test_valid_dag_topological_order():
    g = DependencyGraph()
    g.add_edge("power", "pump", "d1")
    g.add_edge("pump", "water", "d2")
    order = g.topological_order()
    assert order.index("power") < order.index("pump")
    assert order.index("pump") < order.index("water")


def test_cycle_rejected_with_path():
    g = DependencyGraph()
    g.add_edge("a", "b", "d1")
    g.add_edge("b", "c", "d2")
    g.add_edge("c", "a", "d3")
    assert g.has_cycle() is True
    with pytest.raises(CycleError, match="cycle"):
        g.topological_order()


# ---------------------------------------------------------------------------
# Provenance
# ---------------------------------------------------------------------------


def test_provenance_choices():
    assert set(Provenance.choices()) == {
        "observed",
        "benchmark",
        "derived",
        "simulated",
        "synthetic",
        "assumed",
    }


# ---------------------------------------------------------------------------
# Serialization / content hash
# ---------------------------------------------------------------------------


def test_deterministic_serialization():
    aid = AssetId.generate()
    a1 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        schema_version="1.0",
    )
    a2 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        schema_version="2.0",  # excluded from hash
    )
    assert content_hash(a1) == content_hash(a2)
    assert canonical_dump(a1) == canonical_dump(a2)


def test_content_hash_stable_across_rebuilds():
    d1 = build_synthetic_district()
    d2 = build_synthetic_district()
    assert d1.content_hash == d2.content_hash


# ---------------------------------------------------------------------------
# Synthetic fixtures
# ---------------------------------------------------------------------------


def test_fixture_integrity():
    d = build_synthetic_district()
    assert len(d.assets) > 0
    assert len(d.ports) > 0
    assert len(d.dependencies) > 0
    assert d.topology.node_count() > 0
    assert d.topology.edge_count() > 0
    assert all(dep.is_assumed for dep in d.dependencies)
    # Deterministic content hash present (SHA-256 hex = 64 chars)
    assert d.content_hash and len(d.content_hash) == 64
