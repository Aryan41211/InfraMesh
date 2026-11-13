"""Power domain adapter: pandapower -> canonical contracts.

Maps pandapower network elements (bus, line, transformer, generator,
load) to canonical Asset / ServicePort / Dependency objects.

When pandapower is not installed, the adapter degrades gracefully:
* ``build()`` raises a clear error explaining the missing dependency.
* ``build_from_synthetic()`` builds from canonical synthetic data without
  pandapower, enabling adapter development and testing before solver
  installation/licensing is approved.

See adapters/power/README.md for installation and licensing requirements.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from domain.asset import Asset, AssetDomain, AssetType, AssetStatus
from domain.dependency import Dependency
from domain.dependency import DependencyResponse
from domain.ids import AssetId, DependencyId, PortId
from domain.port import PortDirection, ServicePort
from domain.provenance import Provenance
from domain.topology import (
    EdgeDirection,
    Topology,
    TopologyDomain,
    TopologyEdge,
    TopologyNode,
    TopologyNodeType,
)
from domain.units import KILOWATT, MEGAWATT, PU, Quantity

from adapters.base import (
    AdapterResult,
    AdapterStatus,
    BaseAdapter,
    AdapterValidationError,
)
from adapters.power.flow_assessment import (
    PowerFlowAssessment,
    assess_power_flow as _assess_power_flow,
)

try:  # pandapower is an optional solver dependency
    import pandapower as pp  # type: ignore

    PANDAPOWER_AVAILABLE = True
    PANDAPOWER_VERSION = getattr(pp, "__version__", "unknown")
except ImportError:  # pragma: no cover - depends on environment
    pp = None  # type: ignore[assignment]
    PANDAPOWER_AVAILABLE = False
    PANDAPOWER_VERSION = None


@dataclass
class PowerAdapterConfig:
    """Configuration for the power adapter.

    Attributes:
        macro_step_seconds: simulation macro-step in seconds.
        base_voltage_kv: nominal base voltage for per-unit calculations.
        include_lines: whether to include line assets.
        include_transformers: whether to include transformer assets.
        provenance: default provenance class for imported assets.
    """

    macro_step_seconds: int = 300
    base_voltage_kv: float = 20.0
    include_lines: bool = True
    include_transformers: bool = True
    provenance: str = "benchmark"


class PowerAdapter(BaseAdapter):
    """Power adapter translating pandapower networks to canonical contracts.

    The adapter maps:
    * pandapower bus -> Asset(type=bus) with power_available ServicePort
    * pandapower line -> Asset(type=line) with line_loading_percent ServicePort
    * pandapower transformer -> Asset(type=transformer) with loading_percent ServicePort
    * pandapower generator -> Asset(type=generator) with supply_mw ServicePort
    * pandapower load -> Asset(type=load) with demand_mw ServicePort

    Dependencies between power assets are created from pandapower
    net.element connectivity and marked as ASSUMED unless sourced from
    a benchmark network.
    """

    def __init__(self, config: Optional[PowerAdapterConfig] = None) -> None:
        super().__init__(config.__dict__ if config else None)
        self.config = config or PowerAdapterConfig()
        self._last_net: Optional[Any] = None
        self._last_assessment: Optional[PowerFlowAssessment] = None

    @property
    def solver_name(self) -> str:
        return "pandapower"

    @property
    def domain(self) -> AssetDomain:
        return AssetDomain.POWER

    def build(self, solver_input: Any = None) -> AdapterResult:
        """Build canonical model from a pandapower network or synthetic data.

        Args:
            solver_input: A pandapower ``pp.pandapowerNet`` object, or None
                to build from synthetic fixture data.

        Returns:
            AdapterResult with canonical power assets, ports, dependencies
            and topology.
        """
        if solver_input is not None and not PANDAPOWER_AVAILABLE:
            return AdapterResult(
                status=AdapterStatus.FAILED,
                errors=[
                    "pandapower is not installed. Install pandapower and "
                    "re-run, or use build_from_synthetic() for synthetic data."
                ],
            )

        if solver_input is None:
            return self._build_from_synthetic()

        return self._build_from_pandapower(solver_input)

    def _build_from_synthetic(self) -> AdapterResult:
        """Build from synthetic fixture data without pandapower.

        Creates a minimal deterministic power network: 2 buses, 1 line,
        1 generator, 1 load, matching domain/fixtures.py composition.
        """
        assets: list[Asset] = []
        ports: list[ServicePort] = []
        dependencies: list[Dependency] = []

        prov = Provenance(self.config.provenance)

        # ---- Buses ----
        bus_a = Asset(
            asset_id=AssetId.from_source("inframesh:synthetic:power", "bus_a"),
            domain=AssetDomain.POWER,
            asset_type=AssetType.BUS,
            label="Bus A",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"nominal_voltage_kv": self.config.base_voltage_kv},
        )
        bus_b = Asset(
            asset_id=AssetId.from_source("inframesh:synthetic:power", "bus_b"),
            domain=AssetDomain.POWER,
            asset_type=AssetType.BUS,
            label="Bus B",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"nominal_voltage_kv": self.config.base_voltage_kv},
        )
        assets.extend([bus_a, bus_b])

        # ---- Line ----
        line_ab = Asset(
            asset_id=AssetId.from_source("inframesh:synthetic:power", "line_ab"),
            domain=AssetDomain.POWER,
            asset_type=AssetType.LINE,
            label="Line A-B",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"length_km": 5.0, "impedance": 0.1},
        )
        assets.append(line_ab)

        # ---- Generator ----
        gen_a = Asset(
            asset_id=AssetId.from_source("inframesh:synthetic:power", "gen_a"),
            domain=AssetDomain.POWER,
            asset_type=AssetType.GENERATOR,
            label="Generator A",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"capacity_mw": 100.0},
        )
        assets.append(gen_a)

        # ---- Load ----
        load_b = Asset(
            asset_id=AssetId.from_source("inframesh:synthetic:power", "load_b"),
            domain=AssetDomain.POWER,
            asset_type=AssetType.LOAD,
            label="Load B",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"demand_mw": 40.0},
        )
        assets.append(load_b)

        # ---- Service ports ----
        ports.extend(
            [
                ServicePort(
                    port_id=PortId.generate(bus_a.asset_id, "power_available"),
                    asset_id=bus_a.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="power",
                    unit=KILOWATT,
                    nominal=Quantity(
                        1000.0, KILOWATT, "instantaneous"
                    ),
                    availability=1.0,
                    provenance=prov,
                ),
                ServicePort(
                    port_id=PortId.generate(bus_b.asset_id, "power_available"),
                    asset_id=bus_b.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="power",
                    unit=KILOWATT,
                    nominal=Quantity(
                        1000.0, KILOWATT, "instantaneous"
                    ),
                    availability=1.0,
                    provenance=prov,
                ),
                ServicePort(
                    port_id=PortId.generate(gen_a.asset_id, "supply_mw"),
                    asset_id=gen_a.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="power",
                    unit=MEGAWATT,
                    nominal=Quantity(100.0, MEGAWATT, "instantaneous"),
                    availability=1.0,
                    provenance=prov,
                ),
                ServicePort(
                    port_id=PortId.generate(load_b.asset_id, "demand_mw"),
                    asset_id=load_b.asset_id,
                    direction=PortDirection.CONSUMES,
                    service_type="power",
                    unit=MEGAWATT,
                    nominal=Quantity(40.0, MEGAWATT, "instantaneous"),
                    availability=1.0,
                    provenance=prov,
                ),
            ]
        )

        # ---- Dependencies (ASSUMED) ----
        dep_gen_bus = Dependency(
            dependency_id=DependencyId.from_source(
                "inframesh:synthetic:power", "gen_a:bus_a"
            ),
            supplier_asset_id=gen_a.asset_id,
            consumer_asset_id=bus_a.asset_id,
            supplier_port_id=PortId.generate(gen_a.asset_id, "supply_mw"),
            consumer_port_id=PortId.generate(bus_a.asset_id, "power_available"),
            service_type="power",
            unit=MEGAWATT,
            response_function=DependencyResponse.ASSUMED_CUSTOM,
            delay_seconds=0.0,
            fail_threshold=0.2,
            restore_threshold=0.5,
            backup_endurance_hours=None,
            provenance=Provenance.ASSUMED,
        )
        dependencies.append(dep_gen_bus)

        # ---- Topology ----
        topo = Topology(name="synthetic_power")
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

        result = AdapterResult(
            status=AdapterStatus.READY,
            assets=assets,
            ports=ports,
            dependencies=dependencies,
            topology=topo,
            solver_name="pandapower",
            solver_version=PANDAPOWER_VERSION,
            config_hash=self.config_hash(),
        )
        self.status = result.status
        self._last_result = result
        return result

    def _build_from_pandapower(self, net: Any) -> AdapterResult:
        """Build from a pandapower network object.

        Maps pandapower elements to canonical assets, ports and
        dependencies. All cross-sector relationships are left to the
        dependency evaluator (P4); this adapter only creates intra-power
        connectivity edges.
        """
        if not PANDAPOWER_AVAILABLE:
            raise AdapterValidationError(
                "pandapower is not installed. Cannot build from "
                "pandapower network. Install pandapower or use "
                "build_from_synthetic()."
            )

        assets: list[Asset] = []
        ports: list[ServicePort] = []
        dependencies: list[Dependency] = []
        prov = Provenance(self.config.provenance)

        # Buses
        for _, bus in net.bus.iterrows():
            asset = Asset(
                asset_id=AssetId.from_source(
                    "pandapower:bus", str(bus.name)
                ),
                domain=AssetDomain.POWER,
                asset_type=AssetType.BUS,
                label=bus.get("name") or f"bus_{bus.name}",
                status=AssetStatus.ACTIVE,
                provenance=prov,
                properties={
                    "nominal_voltage_kv": float(bus.get(
                        "vn_kv", self.config.base_voltage_kv
                    )),
                },
            )
            assets.append(asset)
            ports.append(
                ServicePort(
                    port_id=PortId.generate(asset.asset_id, "power_available"),
                    asset_id=asset.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="power",
                    unit=KILOWATT,
                    nominal=None,
                    availability=1.0,
                    provenance=prov,
                )
            )

        # Lines
        if self.config.include_lines and "line" in net:
            for _, line in net.line.iterrows():
                asset = Asset(
                    asset_id=AssetId.from_source(
                        "pandapower:line", str(line.name)
                    ),
                    domain=AssetDomain.POWER,
                    asset_type=AssetType.LINE,
                    label=line.get("name") or f"line_{line.name}",
                    status=AssetStatus.ACTIVE,
                    provenance=prov,
                    properties={
                        "length_km": float(line.get("length_km", 0.0)),
                        "impedance": float(line.get("r_ohm_per_km", 0.0)),
                    },
                )
                assets.append(asset)
                ports.append(
                    ServicePort(
                        port_id=PortId.generate(asset.asset_id, "line_loading_percent"),
                        asset_id=asset.asset_id,
                        direction=PortDirection.PROVIDES,
                        service_type="power",
                        unit=PU,
                        nominal=Quantity(100.0, PU, "instantaneous"),
                        availability=1.0,
                        provenance=prov,
                    )
                )

        # Generators
        if "gen" in net:
            for _, gen in net.gen.iterrows():
                asset = Asset(
                    asset_id=AssetId.from_source(
                        "pandapower:gen", str(gen.name)
                    ),
                    domain=AssetDomain.POWER,
                    asset_type=AssetType.GENERATOR,
                    label=gen.get("name") or f"gen_{gen.name}",
                    status=AssetStatus.ACTIVE,
                    provenance=prov,
                    properties={"capacity_mw": float(gen.get("p_mw", 0.0))},
                )
                assets.append(asset)
                ports.append(
                    ServicePort(
                        port_id=PortId.generate(asset.asset_id, "supply_mw"),
                        asset_id=asset.asset_id,
                        direction=PortDirection.PROVIDES,
                        service_type="power",
                        unit=MEGAWATT,
                        nominal=Quantity(
                            float(gen.get("p_mw", 0.0)), MEGAWATT,
                            "instantaneous"
                        ),
                        availability=1.0,
                        provenance=prov,
                    )
                )

        # Loads
        if "load" in net:
            for _, load in net.load.iterrows():
                asset = Asset(
                    asset_id=AssetId.from_source(
                        "pandapower:load", str(load.name)
                    ),
                    domain=AssetDomain.POWER,
                    asset_type=AssetType.LOAD,
                    label=load.get("name") or f"load_{load.name}",
                    status=AssetStatus.ACTIVE,
                    provenance=prov,
                    properties={"demand_mw": float(load.get("p_mw", 0.0))},
                )
                assets.append(asset)
                ports.append(
                    ServicePort(
                        port_id=PortId.generate(asset.asset_id, "demand_mw"),
                        asset_id=asset.asset_id,
                        direction=PortDirection.CONSUMES,
                        service_type="power",
                        unit=MEGAWATT,
                        nominal=Quantity(
                            float(load.get("p_mw", 0.0)), MEGAWATT,
                            "instantaneous"
                        ),
                        availability=1.0,
                        provenance=prov,
                    )
                )

        result = AdapterResult(
            status=AdapterStatus.READY,
            assets=assets,
            ports=ports,
            dependencies=dependencies,
            topology=None,
            solver_name="pandapower",
            solver_version=PANDAPOWER_VERSION,
            config_hash=self.config_hash(),
        )
        self.status = result.status
        self._last_result = result
        return result

    def assess_power_flow(self, net: Optional[Any] = None) -> PowerFlowAssessment:
        """Assess a solved pandapower network.

        Delegates to :func:`adapters.power.flow_assessment.assess_power_flow`
        to produce a structured, numerically-grounded assessment of voltage
        limits, line thermal loading, transformer loading, PV set-point
        adherence and power balance.

        Args:
            net: A pandapower network solved with ``pp.runpp(net)``. If
                None, uses the last network stored by ``run_power_flow()``.

        Returns:
            A :class:`PowerFlowAssessment`.
        """
        if net is None:
            if self._last_net is None:
                raise AdapterValidationError(
                    "No solved network available. Call run_power_flow() "
                    "first or pass a solved network."
                )
            net = self._last_net
        return _assess_power_flow(net)

    def run_power_flow(self, net: Any) -> PowerFlowAssessment:
        """Run the pandapower power flow solver and assess the results.

        Runs ``pp.runpp(net)`` on the supplied network, stores the solved
        network, and produces a structured power-flow assessment. The
        assessment can be retrieved with :meth:`get_power_flow_assessment`.

        Args:
            net: A pandapower network object (unsolved).

        Returns:
            A :class:`PowerFlowAssessment` of the solved network.

        Raises:
            AdapterValidationError: If pandapower is not installed.
        """
        if not PANDAPOWER_AVAILABLE:
            raise AdapterValidationError(
                "pandapower is not installed. Cannot run power flow. "
                "Install pandapower and re-run."
            )
        pp.runpp(net)
        self._last_net = net
        self._last_assessment = _assess_power_flow(net)
        return self._last_assessment

    def get_power_flow_assessment(self) -> Optional[PowerFlowAssessment]:
        """Return the last power-flow assessment, or None if not yet run."""
        return self._last_assessment

    def validate(self) -> bool:
        """Run power adapter self-validation before coupling (P2 gate).

        Checks:
        * All assets have valid domain/type pairs.
        * All ports reference existing assets.
        * All dependencies reference existing ports.
        * Dependency graph is acyclic (delegated to domain/graph.py).
        * Configuration is deterministic (config_hash is stable).

        Returns True if validation passes.
        Raises AdapterValidationError if validation fails.
        """
        errors: list[str] = []

        result = self._last_result
        if result is None:
            raise AdapterValidationError(
                "Power adapter has not been built. Call build() first."
            )

        # Validate asset domain/type compatibility.
        from domain.asset import _VALID_TYPE_BY_DOMAIN  # noqa: WPS437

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

        # Validate dependency-port references.
        port_ids = {p.port_id for p in result.ports}
        for dep in result.dependencies:
            if dep.supplier_port_id not in port_ids:
                errors.append(
                    f"Dependency {dep.dependency_id.value}: supplier port "
                    f"{dep.supplier_port_id.value} not found"
                )
            if dep.consumer_port_id not in port_ids:
                errors.append(
                    f"Dependency {dep.dependency_id.value}: consumer port "
                    f"{dep.consumer_port_id.value} not found"
                )

        # Validate dependency graph is acyclic.
        if result.dependencies:
            from domain.graph import DependencyGraph  # noqa: WPS437

            g = DependencyGraph()
            for dep in result.dependencies:
                g.add_edge(
                    dep.supplier_asset_id.value,
                    dep.consumer_asset_id.value,
                    dep.dependency_id.value,
                )
            if g.has_cycle():
                errors.append(
                    "Power adapter dependency graph contains a cycle "
                    "(ADR-006: MVP graph must be acyclic)"
                )

        # Validate config hash determinism.
        h1 = self.config_hash()
        h2 = self.config_hash()
        if h1 is not None and h1 != h2:
            errors.append("Power adapter config hash is not deterministic")

        if errors:
            self.status = AdapterStatus.FAILED
            raise AdapterValidationError(
                f"Power adapter validation failed: {'; '.join(errors)}"
            )

        self.status = AdapterStatus.VALIDATED
        return True
