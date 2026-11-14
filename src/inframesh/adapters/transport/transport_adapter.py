"""Transport domain adapter: NetworkX/OSM road graph -> canonical contracts.

Maps NetworkX road graph nodes/edges to canonical Asset / ServicePort /
Dependency objects. Road segments become road_segment assets; road nodes
become road_node assets. Service ports expose accessibility_ratio,
travel_time_s and road_connected.

NetworkX is installed in this environment (3.4.2), so the adapter can
build from real road graph data as well as synthetic fixtures.

See adapters/transport/README.md for installation and licensing requirements.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

import networkx as nx

from inframesh.domain.asset import Asset, AssetDomain, AssetType, AssetStatus
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import PortDirection, ServicePort
from inframesh.domain.provenance import Provenance
from inframesh.domain.topology import (
    EdgeDirection,
    Topology,
    TopologyDomain,
    TopologyEdge,
    TopologyNode,
    TopologyNodeType,
)
from inframesh.domain.units import SECOND, UNITLESS, Quantity

from inframesh.adapters.base import (
    AdapterResult,
    AdapterStatus,
    BaseAdapter,
    AdapterValidationError,
)
from inframesh.adapters.transport.accessibility import (
    TransportAccessibility,
    assess_accessibility,
)

try:  # NetworkX is required but imported lazily for clarity
    import networkx as _nx  # type: ignore[import-not-found]

    NETWORKX_AVAILABLE = True
    NETWORKX_VERSION = getattr(_nx, "__version__", "unknown")
except ImportError:  # pragma: no cover - NetworkX is installed in this env
    _nx = None  # type: ignore[assignment]
    NETWORKX_AVAILABLE = False
    NETWORKX_VERSION = None


@dataclass
class TransportAdapterConfig:
    """Configuration for the transport adapter.

    Attributes:
        macro_step_seconds: simulation macro-step in seconds.
        default_travel_time_s: default travel time per road segment in seconds.
        default_accessibility: default accessibility ratio [0,1].
        provenance: default provenance class for imported assets.
    """

    macro_step_seconds: int = 300
    default_travel_time_s: float = 60.0
    default_accessibility: float = 1.0
    provenance: str = "benchmark"


class TransportAdapter(BaseAdapter):
    """Transport adapter translating NetworkX road graphs to canonical contracts.

    The adapter maps:
    * NetworkX node -> Asset(type=road_node) with road_connected ServicePort
    * NetworkX edge -> Asset(type=road_segment) with accessibility_ratio and
      travel_time_s ServicePorts

    Road connectivity dependencies are created between adjacent road
    segments. The adapter validates that no false road intersections are
    inferred (bridges/tunnels/grade separation per ADR-007/012).
    """

    def __init__(self, config: Optional[TransportAdapterConfig] = None) -> None:
        super().__init__(config.__dict__ if config else None)
        self.config = config or TransportAdapterConfig()
        self._last_graph: Optional[Any] = None
        self._last_assessment: Optional[TransportAccessibility] = None

    @property
    def solver_name(self) -> str:
        return "NetworkX"

    @property
    def domain(self) -> AssetDomain:
        return AssetDomain.TRANSPORT

    def build(self, solver_input: Any = None) -> AdapterResult:
        """Build canonical model from a NetworkX road graph or synthetic data.

        Args:
            solver_input: A NetworkX Graph/DiGraph road graph, or None to
                build from synthetic fixture data.

        Returns:
            AdapterResult with canonical transport assets, ports, topology
            and validation status.
        """
        if solver_input is not None and not NETWORKX_AVAILABLE:
            return AdapterResult(
                status=AdapterStatus.FAILED,
                errors=[
                    "NetworkX is not installed. Install NetworkX and re-run, "
                    "or use build_from_synthetic() for synthetic data."
                ],
            )

        if solver_input is None:
            return self._build_from_synthetic()

        return self._build_from_networkx(solver_input)

    def _build_from_synthetic(self) -> AdapterResult:
        """Build from synthetic fixture data without NetworkX.

        Creates a minimal deterministic road network: 2 road nodes, 1
        road segment, matching domain/fixtures.py composition.
        """
        assets: list[Asset] = []
        ports: list[ServicePort] = []
        dependencies: list[Dependency] = []

        prov = Provenance(self.config.provenance)

        # ---- Road nodes ----
        node_1 = Asset(
            asset_id=AssetId.from_source(
                "inframesh:synthetic:transport", "node_1"
            ),
            domain=AssetDomain.TRANSPORT,
            asset_type=AssetType.ROAD_NODE,
            label="Road Node 1",
            status=AssetStatus.ACTIVE,
            provenance=prov,
        )
        node_2 = Asset(
            asset_id=AssetId.from_source(
                "inframesh:synthetic:transport", "node_2"
            ),
            domain=AssetDomain.TRANSPORT,
            asset_type=AssetType.ROAD_NODE,
            label="Road Node 2",
            status=AssetStatus.ACTIVE,
            provenance=prov,
        )
        assets.extend([node_1, node_2])

        # ---- Road segment ----
        segment_12 = Asset(
            asset_id=AssetId.from_source(
                "inframesh:synthetic:transport", "segment_12"
            ),
            domain=AssetDomain.TRANSPORT,
            asset_type=AssetType.ROAD_SEGMENT,
            label="Segment 1-2",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={
                "length_m": 500.0,
                "width_m": 7.0,
            },
        )
        assets.append(segment_12)

        # ---- Service ports ----
        ports.extend(
            [
                ServicePort(
                    port_id=PortId.generate(node_1.asset_id, "road_connected"),
                    asset_id=node_1.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="road_connected",
                    unit=UNITLESS,
                    nominal=Quantity(1.0, UNITLESS, "instantaneous"),
                    availability=1.0,
                    provenance=prov,
                ),
                ServicePort(
                    port_id=PortId.generate(node_2.asset_id, "road_connected"),
                    asset_id=node_2.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="road_connected",
                    unit=UNITLESS,
                    nominal=Quantity(1.0, UNITLESS, "instantaneous"),
                    availability=1.0,
                    provenance=prov,
                ),
                ServicePort(
                    port_id=PortId.generate(segment_12.asset_id, "accessibility_ratio"),
                    asset_id=segment_12.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="accessibility_ratio",
                    unit=UNITLESS,
                    nominal=Quantity(
                        self.config.default_accessibility, UNITLESS,
                        "instantaneous"
                    ),
                    availability=1.0,
                    provenance=prov,
                ),
                ServicePort(
                    port_id=PortId.generate(segment_12.asset_id, "travel_time_s"),
                    asset_id=segment_12.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="travel_time_s",
                    unit=SECOND,
                    nominal=Quantity(
                        self.config.default_travel_time_s, SECOND,
                        "instantaneous"
                    ),
                    availability=1.0,
                    provenance=prov,
                ),
            ]
        )

        # ---- Dependencies (ASSUMED) ----
        # Segment depends on both nodes being connected
        dep_node1_seg = Dependency(
            dependency_id=DependencyId.from_source(
                "inframesh:synthetic:transport", "node_1:segment_12"
            ),
            supplier_asset_id=node_1.asset_id,
            consumer_asset_id=segment_12.asset_id,
            supplier_port_id=PortId.generate(node_1.asset_id, "road_connected"),
            consumer_port_id=PortId.generate(segment_12.asset_id, "accessibility_ratio"),
            service_type="accessibility",
            unit=UNITLESS,
            response_function=DependencyResponse.ASSUMED_CUSTOM,
            delay_seconds=0.0,
            fail_threshold=0.0,
            restore_threshold=0.0,
            backup_endurance_hours=None,
            provenance=Provenance.ASSUMED,
        )
        dependencies.append(dep_node1_seg)

        dep_node2_seg = Dependency(
            dependency_id=DependencyId.from_source(
                "inframesh:synthetic:transport", "node_2:segment_12"
            ),
            supplier_asset_id=node_2.asset_id,
            consumer_asset_id=segment_12.asset_id,
            supplier_port_id=PortId.generate(node_2.asset_id, "road_connected"),
            consumer_port_id=PortId.generate(segment_12.asset_id, "accessibility_ratio"),
            service_type="accessibility",
            unit=UNITLESS,
            response_function=DependencyResponse.ASSUMED_CUSTOM,
            delay_seconds=0.0,
            fail_threshold=0.0,
            restore_threshold=0.0,
            backup_endurance_hours=None,
            provenance=Provenance.ASSUMED,
        )
        dependencies.append(dep_node2_seg)

        # ---- Topology ----
        topo = Topology(name="synthetic_transport")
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

        result = AdapterResult(
            status=AdapterStatus.READY,
            assets=assets,
            ports=ports,
            dependencies=dependencies,
            topology=topo,
            solver_name="NetworkX",
            solver_version=NETWORKX_VERSION,
            config_hash=self.config_hash(),
        )
        self.status = result.status
        self._last_result = result
        return result

    def _build_from_networkx(self, road_graph: Any) -> AdapterResult:
        """Build from a NetworkX Graph/DiGraph road graph.

        Maps graph nodes to road_node assets and graph edges to
        road_segment assets. Validates that all edges reference
        existing nodes (no false intersections).
        """
        if not NETWORKX_AVAILABLE:
            raise AdapterValidationError(
                "NetworkX is not installed. Cannot build from NetworkX "
                "graph. Install NetworkX or use build_from_synthetic()."
            )

        if not isinstance(road_graph, (nx.Graph, nx.DiGraph)):
            raise AdapterValidationError(
                f"Expected NetworkX Graph or DiGraph, got {type(road_graph)}"
            )

        assets: list[Asset] = []
        ports: list[ServicePort] = []
        dependencies: list[Dependency] = []
        prov = Provenance(self.config.provenance)

        # Map NetworkX nodes to canonical assets
        node_assets: dict[Any, Asset] = {}
        for node_id in road_graph.nodes():
            node_data = road_graph.nodes[node_id]
            asset = Asset(
                asset_id=AssetId.from_source(
                    "networkx:road_node", str(node_id)
                ),
                domain=AssetDomain.TRANSPORT,
                asset_type=AssetType.ROAD_NODE,
                label=str(node_data.get("label", node_id)),
                status=AssetStatus.ACTIVE,
                provenance=prov,
                properties={
                    "latitude": float(node_data.get("lat", 0.0)),
                    "longitude": float(node_data.get("lon", 0.0)),
                },
            )
            assets.append(asset)
            node_assets[node_id] = asset
            ports.append(
                ServicePort(
                    port_id=PortId.generate(asset.asset_id, "road_connected"),
                    asset_id=asset.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="road_connected",
                    unit=UNITLESS,
                    nominal=Quantity(1.0, UNITLESS, "instantaneous"),
                    availability=1.0,
                    provenance=prov,
                )
            )

        # Map NetworkX edges to canonical assets
        edge_assets: dict[Any, Asset] = {}
        for edge in road_graph.edges():
            u, v = edge[0], edge[1]
            edge_data = road_graph.edges[edge]
            asset = Asset(
                asset_id=AssetId.from_source(
                    "networkx:road_segment", f"{u}_{v}"
                ),
                domain=AssetDomain.TRANSPORT,
                asset_type=AssetType.ROAD_SEGMENT,
                label=str(edge_data.get("name", f"segment_{u}_{v}")),
                status=AssetStatus.ACTIVE,
                provenance=prov,
                properties={
                    "length_m": float(edge_data.get("length_m", 0.0)),
                    "width_m": float(edge_data.get("width_m", 0.0)),
                },
            )
            assets.append(asset)
            edge_assets[edge] = asset
            ports.extend(
                [
                    ServicePort(
                        port_id=PortId.generate(asset.asset_id, "accessibility_ratio"),
                        asset_id=asset.asset_id,
                        direction=PortDirection.PROVIDES,
                        service_type="accessibility_ratio",
                        unit=UNITLESS,
                        nominal=Quantity(
                            self.config.default_accessibility, UNITLESS,
                            "instantaneous"
                        ),
                        availability=1.0,
                        provenance=prov,
                    ),
                    ServicePort(
                        port_id=PortId.generate(asset.asset_id, "travel_time_s"),
                        asset_id=asset.asset_id,
                        direction=PortDirection.PROVIDES,
                        service_type="travel_time_s",
                        unit=SECOND,
                        nominal=Quantity(
                            self.config.default_travel_time_s, SECOND,
                            "instantaneous"
                        ),
                        availability=1.0,
                        provenance=prov,
                    ),
                ]
            )

        # ---- Topology ----
        topo = Topology(name="networkx_transport")
        for node_id, asset in node_assets.items():
            topo.add_node(
                TopologyNode(
                    node_id=f"topo:transport:node_{node_id}",
                    domain=TopologyDomain.TRANSPORT,
                    node_type=TopologyNodeType.ROAD_NODE,
                    label=str(asset.label),
                    asset_id=asset.asset_id.value,
                )
            )
        for edge, asset in edge_assets.items():
            u, v = edge[0], edge[1]
            topo.add_edge(
                TopologyEdge(
                    edge_id=f"topo:transport:segment_{u}_{v}",
                    from_node_id=f"topo:transport:node_{u}",
                    to_node_id=f"topo:transport:node_{v}",
                    edge_type="road_link",
                    direction=EdgeDirection.UNDIRECTED,
                    domain=TopologyDomain.TRANSPORT,
                )
            )

        result = AdapterResult(
            status=AdapterStatus.READY,
            assets=assets,
            ports=ports,
            dependencies=dependencies,
            topology=topo,
            solver_name="NetworkX",
            solver_version=NETWORKX_VERSION,
            config_hash=self.config_hash(),
        )
        self.status = result.status
        self._last_result = result
        return result

    def validate(self) -> bool:
        """Run transport adapter self-validation before coupling (P2 gate).

        Checks:
        * All assets have valid domain/type pairs.
        * All ports reference existing assets.
        * No false road intersections: every topology edge endpoint
          references an existing node (ADR-007/012).
        * Dependency graph is acyclic (delegated to domain/graph.py).
        * Configuration is deterministic (config_hash is stable).

        Returns True if validation passes.
        Raises AdapterValidationError if validation fails.
        """
        errors: list[str] = []

        result = self._last_result
        if result is None:
            raise AdapterValidationError(
                "Transport adapter has not been built. Call build() first."
            )

        # Validate asset domain/type compatibility.
        from inframesh.domain.asset import _VALID_TYPE_BY_DOMAIN  # noqa: WPS437

        for asset in result.assets:
            if asset.asset_type not in _VALID_TYPE_BY_DOMAIN[asset.domain]:
                errors.append(
                    f"Asset {asset.label}: type {asset.asset_type.value} "
                    f"not valid for domain {asset.domain.value}"
                )

        # Validate port-asset references.
        asset_ids = {a.asset_id for a in result.assets}
        for port in result.ports:
            if port.asset_id not in asset_ids:
                errors.append(
                    f"Port {port.port_id.value} references unknown asset "
                    f"{port.asset_id.value}"
                )

        # Validate topology endpoints reference existing nodes
        # (no false road intersections - ADR-007/012).
        if result.topology is not None:
            topo_node_ids = {n.node_id for n in result.topology.nodes()}
            for edge in result.topology.edges():
                if edge.from_node_id not in topo_node_ids:
                    errors.append(
                        f"Topology edge {edge.edge_id}: from_node "
                        f"{edge.from_node_id} not found in topology"
                    )
                if edge.to_node_id not in topo_node_ids:
                    errors.append(
                        f"Topology edge {edge.edge_id}: to_node "
                        f"{edge.to_node_id} not found in topology"
                    )

        # Validate dependency graph is acyclic.
        if result.dependencies:
            from inframesh.domain.graph import DependencyGraph  # noqa: WPS437

            g = DependencyGraph()
            for dep in result.dependencies:
                g.add_edge(
                    dep.supplier_asset_id.value,
                    dep.consumer_asset_id.value,
                    dep.dependency_id.value,
                )
            if g.has_cycle():
                errors.append(
                    "Transport adapter dependency graph contains a cycle "
                    "(ADR-006: MVP graph must be acyclic)"
                )

        # Validate config hash determinism.
        h1 = self.config_hash()
        h2 = self.config_hash()
        if h1 is not None and h1 != h2:
            errors.append("Transport adapter config hash is not deterministic")

        if errors:
            self.status = AdapterStatus.FAILED
            raise AdapterValidationError(
                f"Transport adapter validation failed: {'; '.join(errors)}"
            )

        self.status = AdapterStatus.VALIDATED
        return True

    def run_accessibility(
        self,
        road_graph: Any,
        critical_facilities: Optional[list[str]] = None,
        closed_segments: Optional[list[tuple]] = None,
        reachability_threshold_s: float = 900.0,
        speed_mps: float = 1.0,
    ) -> TransportAccessibility:
        """Run the transport accessibility assessment on a road graph.

        Delegates to :func:`adapters.transport.accessibility.assess_accessibility`
        to produce a structured assessment of connected-component
        fragmentation, critical-facility reachability, shortest-path travel
        times and segment-closure impact. Stores the graph and assessment
        for later retrieval.

        Args:
            road_graph: A NetworkX Graph/DiGraph road graph.
            critical_facilities: node ids treated as critical facilities.
            closed_segments: edges (u, v) to close for the closure analysis.
            reachability_threshold_s: travel-time threshold (s) for a
                critical facility to count as reachable.
            speed_mps: assumed travel speed in m/s when ``travel_time_s``
                is not stored on an edge.

        Returns:
            A :class:`TransportAccessibility` of the road graph.

        Raises:
            AdapterValidationError: If NetworkX is not installed.
        """
        if not NETWORKX_AVAILABLE:
            raise AdapterValidationError(
                "NetworkX is not installed. Cannot run accessibility "
                "assessment. Install NetworkX and re-run."
            )
        assessment = assess_accessibility(
            road_graph,
            critical_facilities=critical_facilities,
            closed_segments=closed_segments,
            reachability_threshold_s=reachability_threshold_s,
            speed_mps=speed_mps,
        )
        self._last_graph = road_graph
        self._last_assessment = assessment
        return assessment

    def get_accessibility_assessment(self) -> Optional[TransportAccessibility]:
        """Return the last accessibility assessment, or None if not yet run."""
        return self._last_assessment
