"""Small deterministic synthetic fixtures for power, water, roads and
critical facilities.

Design rules:

* Deterministic: every ID is derived from a fixed source namespace so the
  same fixture is reproducible across runs.
* Small enough for unit tests; NOT representative of any real city.
* Explicitly labelled synthetic — does NOT represent Pune infrastructure
  (ADR-012; charter ethical boundary).
* All dependencies are explicitly ASSUMED with sensitivity sweep noted.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .asset import Asset, AssetDomain, AssetType, AssetStatus
from .dependency import Dependency, DependencyResponse
from .provenance import Provenance
from .ids import AssetId, DependencyId, PortId
from .port import PortDirection, ServicePort
from .serialization import content_hash
from .topology import (
    EdgeDirection,
    Topology,
    TopologyDomain,
    TopologyEdge,
    TopologyNode,
    TopologyNodeType,
)
from .units import KILOWATT, KILOPASCAL, Quantity

FICTIVE_NAMESPACE = "inframesh:synthetic:district_alpha"


def _aid(native_id: str) -> AssetId:
    return AssetId.from_source(FICTIVE_NAMESPACE, native_id)


def _pid(asset_id: AssetId, port_name: str) -> PortId:
    return PortId.generate(asset_id, port_name)


@dataclass
class SyntheticDistrict:
    """A complete small synthetic district model bundle."""

    assets: list[Asset]
    ports: list[ServicePort]
    topology: Topology
    dependencies: list[Dependency]
    content_hash: str


def build_synthetic_district() -> SyntheticDistrict:
    """Build a deterministic synthetic district.

    Contains:
      * Power: 2 buses, 1 line, 1 generator, 1 load
      * Water: 1 reservoir, 1 tank, 2 junctions, 2 pipes, 1 pump
      * Transport: 2 road nodes, 1 road segment
      * Facilities: 1 hospital, 1 depot
      * Cross-sector dependencies: power->pump (ASSUMED), pump->water
        pressure (ASSUMED)

    Road accessibility (road closure -> crew travel) is not modelled as a
    dependency in this fixture; it is a future recovery/transport concern
    for P5/P6.

    All assets are synthetic input fixtures (provenance: synthetic); none
    represent Pune or any real city (ADR-012; charter ethical boundary).
    """
    assets: list[Asset] = []
    ports: list[ServicePort] = []

    # ---------------- Power ----------------
    bus_a = Asset(
        asset_id=_aid("power:bus_a"),
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="Bus A",
        provenance=Provenance.SYNTHETIC,
    )
    bus_b = Asset(
        asset_id=_aid("power:bus_b"),
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="Bus B",
        provenance=Provenance.SYNTHETIC,
    )
    line_ab = Asset(
        asset_id=_aid("power:line_ab"),
        domain=AssetDomain.POWER,
        asset_type=AssetType.LINE,
        label="Line A-B",
        provenance=Provenance.SYNTHETIC,
    )
    gen_a = Asset(
        asset_id=_aid("power:gen_a"),
        domain=AssetDomain.POWER,
        asset_type=AssetType.GENERATOR,
        label="Generator A",
        provenance=Provenance.SYNTHETIC,
    )
    load_b = Asset(
        asset_id=_aid("power:load_b"),
        domain=AssetDomain.POWER,
        asset_type=AssetType.LOAD,
        label="Load B",
        provenance=Provenance.SYNTHETIC,
    )
    assets.extend([bus_a, bus_b, line_ab, gen_a, load_b])

    ports.extend(
        [
            ServicePort(
                port_id=_pid(bus_a.asset_id, "power_available"),
                asset_id=bus_a.asset_id,
                direction=PortDirection.PROVIDES,
                service_type="power",
                unit=KILOWATT,
                nominal=Quantity(1000.0, KILOWATT, "instantaneous"),
                availability=1.0,
                provenance=Provenance.SYNTHETIC,
            ),
            ServicePort(
                port_id=_pid(load_b.asset_id, "power_consumed"),
                asset_id=load_b.asset_id,
                direction=PortDirection.CONSUMES,
                service_type="power",
                unit=KILOWATT,
                nominal=Quantity(400.0, KILOWATT, "instantaneous"),
                availability=1.0,
                provenance=Provenance.SYNTHETIC,
            ),
        ]
    )

    # ---------------- Water ----------------
    reservoir = Asset(
        asset_id=_aid("water:reservoir_1"),
        domain=AssetDomain.WATER,
        asset_type=AssetType.RESERVOIR,
        label="Reservoir 1",
        provenance=Provenance.SYNTHETIC,
    )
    tank = Asset(
        asset_id=_aid("water:tank_1"),
        domain=AssetDomain.WATER,
        asset_type=AssetType.TANK,
        label="Tank 1",
        provenance=Provenance.SYNTHETIC,
    )
    junction_a = Asset(
        asset_id=_aid("water:junction_a"),
        domain=AssetDomain.WATER,
        asset_type=AssetType.JUNCTION,
        label="Junction A",
        provenance=Provenance.SYNTHETIC,
    )
    junction_b = Asset(
        asset_id=_aid("water:junction_b"),
        domain=AssetDomain.WATER,
        asset_type=AssetType.JUNCTION,
        label="Junction B",
        provenance=Provenance.SYNTHETIC,
    )
    pipe_ra = Asset(
        asset_id=_aid("water:pipe_res_a"),
        domain=AssetDomain.WATER,
        asset_type=AssetType.PIPE,
        label="Pipe Reservoir-A",
        provenance=Provenance.SYNTHETIC,
    )
    pipe_ab = Asset(
        asset_id=_aid("water:pipe_a_b"),
        domain=AssetDomain.WATER,
        asset_type=AssetType.PIPE,
        label="Pipe A-B",
        provenance=Provenance.SYNTHETIC,
    )
    pump_ab = Asset(
        asset_id=_aid("water:pump_ab"),
        domain=AssetDomain.WATER,
        asset_type=AssetType.PUMP,
        label="Pump A-B",
        provenance=Provenance.SYNTHETIC,
    )
    assets.extend(
        [reservoir, tank, junction_a, junction_b, pipe_ra, pipe_ab, pump_ab]
    )

    ports.extend(
        [
            ServicePort(
                port_id=_pid(pump_ab.asset_id, "water_flow"),
                asset_id=pump_ab.asset_id,
                direction=PortDirection.PROVIDES,
                service_type="water_flow",
                unit=KILOPASCAL,
                nominal=Quantity(50.0, KILOPASCAL, "instantaneous"),
                availability=1.0,
                provenance=Provenance.SYNTHETIC,
            ),
            ServicePort(
                port_id=_pid(junction_b.asset_id, "pressure_consumed"),
                asset_id=junction_b.asset_id,
                direction=PortDirection.CONSUMES,
                service_type="pressure",
                unit=KILOPASCAL,
                nominal=Quantity(40.0, KILOPASCAL, "instantaneous"),
                availability=1.0,
                provenance=Provenance.SYNTHETIC,
            ),
        ]
    )

    # ---------------- Transport ----------------
    node_1 = Asset(
        asset_id=_aid("transport:node_1"),
        domain=AssetDomain.TRANSPORT,
        asset_type=AssetType.ROAD_NODE,
        label="Road Node 1",
        provenance=Provenance.SYNTHETIC,
    )
    node_2 = Asset(
        asset_id=_aid("transport:node_2"),
        domain=AssetDomain.TRANSPORT,
        asset_type=AssetType.ROAD_NODE,
        label="Road Node 2",
        provenance=Provenance.SYNTHETIC,
    )
    segment_12 = Asset(
        asset_id=_aid("transport:segment_12"),
        domain=AssetDomain.TRANSPORT,
        asset_type=AssetType.ROAD_SEGMENT,
        label="Segment 1-2",
        provenance=Provenance.SYNTHETIC,
    )
    assets.extend([node_1, node_2, segment_12])

    # ---------------- Facilities ----------------
    hospital = Asset(
        asset_id=_aid("facility:hospital_1"),
        domain=AssetDomain.FACILITY,
        asset_type=AssetType.FACILITY,
        label="Hospital 1",
        provenance=Provenance.SYNTHETIC,
    )
    depot = Asset(
        asset_id=_aid("facility:depot_1"),
        domain=AssetDomain.FACILITY,
        asset_type=AssetType.DEPOT,
        label="Depot 1",
        provenance=Provenance.SYNTHETIC,
    )
    assets.extend([hospital, depot])

    # ---------------- Topology ----------------
    topo = Topology(name="district_alpha")
    # Power topology
    topo.add_node(
        TopologyNode(
            node_id="topo:power:bus_a",
            domain=TopologyDomain.POWER,
            node_type=TopologyNodeType.BUS,
            label="Bus A",
            asset_id=bus_a.asset_id.value,
        )
    )
    topo.add_node(
        TopologyNode(
            node_id="topo:power:bus_b",
            domain=TopologyDomain.POWER,
            node_type=TopologyNodeType.BUS,
            label="Bus B",
            asset_id=bus_b.asset_id.value,
        )
    )
    topo.add_edge(
        TopologyEdge(
            edge_id="topo:power:line_ab",
            from_node_id="topo:power:bus_a",
            to_node_id="topo:power:bus_b",
            edge_type="feeder",
            direction=EdgeDirection.UNDIRECTED,
            domain=TopologyDomain.POWER,
        )
    )
    # Water topology
    topo.add_node(
        TopologyNode(
            node_id="topo:water:junction_a",
            domain=TopologyDomain.WATER,
            node_type=TopologyNodeType.JUNCTION,
            label="Junction A",
            asset_id=junction_a.asset_id.value,
        )
    )
    topo.add_node(
        TopologyNode(
            node_id="topo:water:junction_b",
            domain=TopologyDomain.WATER,
            node_type=TopologyNodeType.JUNCTION,
            label="Junction B",
            asset_id=junction_b.asset_id.value,
        )
    )
    topo.add_edge(
        TopologyEdge(
            edge_id="topo:water:pipe_ab",
            from_node_id="topo:water:junction_a",
            to_node_id="topo:water:junction_b",
            edge_type="pipe",
            direction=EdgeDirection.DIRECTED,
            domain=TopologyDomain.WATER,
        )
    )
    # Transport topology
    topo.add_node(
        TopologyNode(
            node_id="topo:transport:node_1",
            domain=TopologyDomain.TRANSPORT,
            node_type=TopologyNodeType.ROAD_NODE,
            label="Road Node 1",
            asset_id=node_1.asset_id.value,
        )
    )
    topo.add_node(
        TopologyNode(
            node_id="topo:transport:node_2",
            domain=TopologyDomain.TRANSPORT,
            node_type=TopologyNodeType.ROAD_NODE,
            label="Road Node 2",
            asset_id=node_2.asset_id.value,
        )
    )
    topo.add_edge(
        TopologyEdge(
            edge_id="topo:transport:segment_12",
            from_node_id="topo:transport:node_1",
            to_node_id="topo:transport:node_2",
            edge_type="road_link",
            direction=EdgeDirection.UNDIRECTED,
            domain=TopologyDomain.TRANSPORT,
        )
    )

    # ---------------- Dependencies (all explicitly ASSUMED) ----------------
    dep_power_pump = Dependency(
        dependency_id=DependencyId.from_source(
            FICTIVE_NAMESPACE, "power:pump_ab"
        ),
        supplier_asset_id=bus_a.asset_id,
        consumer_asset_id=pump_ab.asset_id,
        supplier_port_id=_pid(bus_a.asset_id, "power_available"),
        consumer_port_id=_pid(pump_ab.asset_id, "water_flow"),
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.ASSUMED_CUSTOM,
        delay_seconds=0.0,
        fail_threshold=0.2,
        restore_threshold=0.5,
        backup_endurance_hours=4.0,
        provenance=Provenance.ASSUMED,
    )
    dep_pump_water = Dependency(
        dependency_id=DependencyId.from_source(
            FICTIVE_NAMESPACE, "pump_ab:junction_b"
        ),
        supplier_asset_id=pump_ab.asset_id,
        consumer_asset_id=junction_b.asset_id,
        supplier_port_id=_pid(pump_ab.asset_id, "water_flow"),
        consumer_port_id=_pid(junction_b.asset_id, "pressure_consumed"),
        service_type="pressure",
        unit=KILOPASCAL,
        response_function=DependencyResponse.ASSUMED_CUSTOM,
        delay_seconds=60.0,
        fail_threshold=0.3,
        restore_threshold=0.6,
        backup_endurance_hours=None,
        provenance=Provenance.ASSUMED,
    )
    dependencies = [dep_power_pump, dep_pump_water]

    # Deterministic content hash over the whole bundle (excluding
    # temporal/run fields per serialization.py).
    bundle = {
        "assets": [content_hash(a) for a in assets],
        "ports": [content_hash(p) for p in ports],
        "topology": {
            "nodes": [content_hash(n) for n in topo.nodes()],
            "edges": [content_hash(e) for e in topo.edges()],
        },
        "dependencies": [content_hash(d) for d in dependencies],
    }
    bundle_hash = content_hash(bundle)

    return SyntheticDistrict(
        assets=assets,
        ports=ports,
        topology=topo,
        dependencies=dependencies,
        content_hash=bundle_hash,
    )
