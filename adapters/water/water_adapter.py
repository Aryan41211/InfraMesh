"""Water domain adapter: WNTR/EPANET -> canonical contracts.

Maps WNTR water network elements (junction, pipe, pump, tank,
reservoir) to canonical Asset / ServicePort / Dependency objects.

When WNTR is not installed, the adapter degrades gracefully:
* ``build()`` raises a clear error explaining the missing dependency.
* ``build_from_synthetic()`` builds from canonical synthetic data without
  WNTR, enabling adapter development and testing before solver
  installation/licensing is approved.

See adapters/water/README.md for installation and licensing requirements.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from domain.asset import Asset, AssetDomain, AssetType, AssetStatus
from domain.dependency import Dependency, DependencyResponse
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
from domain.units import KILOPASCAL, Quantity

from adapters.base import (
    AdapterResult,
    AdapterStatus,
    BaseAdapter,
    AdapterValidationError,
)
from adapters.water.hydraulic_assessment import (
    HydraulicAssessment,
    assess_hydraulics as _assess_hydraulics,
)

try:  # WNTR is an optional solver dependency
    import wntr  # type: ignore

    WNTR_AVAILABLE = True
    WNTR_VERSION = getattr(wntr, "__version__", "unknown")
except ImportError:  # pragma: no cover - depends on environment
    wntr = None  # type: ignore[assignment]
    WNTR_AVAILABLE = False
    WNTR_VERSION = None


@dataclass
class WaterAdapterConfig:
    """Configuration for the water adapter.

    Attributes:
        macro_step_seconds: simulation macro-step in seconds.
        reporting_timestep_hours: WNTR reporting timestep in hours.
        provenance: default provenance class for imported assets.
    """

    macro_step_seconds: int = 300
    reporting_timestep_hours: float = 1.0
    provenance: str = "benchmark"


class WaterAdapter(BaseAdapter):
    """Water adapter translating WNTR/EPANET networks to canonical contracts.

    The adapter maps:
    * WNTR junction -> Asset(type=junction) with pressure_consumed ServicePort
    * WNTR pipe -> Asset(type=pipe) with flow_m3h ServicePort
    * WNTR pump -> Asset(type=pump) with water_flow ServicePort
    * WNTR tank -> Asset(type=tank) with tank_level ServicePort
    * WNTR reservoir -> Asset(type=reservoir) with pressure_service ServicePort

    Dependencies between water assets are created from WNTR network
    connectivity and marked as ASSUMED unless sourced from a benchmark
    network.
    """

    def __init__(self, config: Optional[WaterAdapterConfig] = None) -> None:
        super().__init__(config.__dict__ if config else None)
        self.config = config or WaterAdapterConfig()
        self._last_wn: Optional[Any] = None
        self._last_results: Optional[Any] = None
        self._last_assessment: Optional[HydraulicAssessment] = None

    @property
    def solver_name(self) -> str:
        return "WNTR"

    @property
    def domain(self) -> AssetDomain:
        return AssetDomain.WATER

    def build(self, solver_input: Any = None) -> AdapterResult:
        """Build canonical model from a WNTR network or synthetic data.

        Args:
            solver_input: A WNTR ``wntr.network.WaterNetworkModel`` object,
                or None to build from synthetic fixture data.

        Returns:
            AdapterResult with canonical water assets, ports, dependencies
            and topology.
        """
        if solver_input is not None and not WNTR_AVAILABLE:
            return AdapterResult(
                status=AdapterStatus.FAILED,
                errors=[
                    "WNTR is not installed. Install WNTR and re-run, or "
                    "use build_from_synthetic() for synthetic data."
                ],
            )

        if solver_input is None:
            return self._build_from_synthetic()

        return self._build_from_wntr(solver_input)

    def _build_from_synthetic(self) -> AdapterResult:
        """Build from synthetic fixture data without WNTR.

        Creates a minimal deterministic water network: 1 reservoir, 1
        tank, 2 junctions, 2 pipes, 1 pump, matching
        domain/fixtures.py composition.
        """
        assets: list[Asset] = []
        ports: list[ServicePort] = []
        dependencies: list[Dependency] = []

        prov = Provenance(self.config.provenance)

        # ---- Reservoir ----
        reservoir = Asset(
            asset_id=AssetId.from_source(
                "inframesh:synthetic:water", "reservoir_1"
            ),
            domain=AssetDomain.WATER,
            asset_type=AssetType.RESERVOIR,
            label="Reservoir 1",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"level_m": 50.0},
        )
        assets.append(reservoir)

        # ---- Tank ----
        tank = Asset(
            asset_id=AssetId.from_source(
                "inframesh:synthetic:water", "tank_1"
            ),
            domain=AssetDomain.WATER,
            asset_type=AssetType.TANK,
            label="Tank 1",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"diameter_m": 5.0, "level_m": 25.0},
        )
        assets.append(tank)

        # ---- Junctions ----
        junction_a = Asset(
            asset_id=AssetId.from_source(
                "inframesh:synthetic:water", "junction_a"
            ),
            domain=AssetDomain.WATER,
            asset_type=AssetType.JUNCTION,
            label="Junction A",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"elevation_m": 10.0},
        )
        junction_b = Asset(
            asset_id=AssetId.from_source(
                "inframesh:synthetic:water", "junction_b"
            ),
            domain=AssetDomain.WATER,
            asset_type=AssetType.JUNCTION,
            label="Junction B",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"elevation_m": 8.0},
        )
        assets.extend([junction_a, junction_b])

        # ---- Pipes ----
        pipe_ra = Asset(
            asset_id=AssetId.from_source(
                "inframesh:synthetic:water", "pipe_res_a"
            ),
            domain=AssetDomain.WATER,
            asset_type=AssetType.PIPE,
            label="Pipe Reservoir-A",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"diameter_mm": 300.0, "length_km": 1.0, "roughness": 0.03},
        )
        pipe_ab = Asset(
            asset_id=AssetId.from_source(
                "inframesh:synthetic:water", "pipe_a_b"
            ),
            domain=AssetDomain.WATER,
            asset_type=AssetType.PIPE,
            label="Pipe A-B",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"diameter_mm": 200.0, "length_km": 0.5, "roughness": 0.03},
        )
        assets.extend([pipe_ra, pipe_ab])

        # ---- Pump ----
        pump_ab = Asset(
            asset_id=AssetId.from_source(
                "inframesh:synthetic:water", "pump_ab"
            ),
            domain=AssetDomain.WATER,
            asset_type=AssetType.PUMP,
            label="Pump A-B",
            status=AssetStatus.ACTIVE,
            provenance=prov,
            properties={"power_kw": 5.0, "head_m": 30.0},
        )
        assets.append(pump_ab)

        # ---- Service ports ----
        ports.extend(
            [
                ServicePort(
                    port_id=PortId.generate(reservoir.asset_id, "pressure_service"),
                    asset_id=reservoir.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="pressure",
                    unit=KILOPASCAL,
                    nominal=Quantity(60.0, KILOPASCAL, "instantaneous"),
                    availability=1.0,
                    provenance=prov,
                ),
                ServicePort(
                    port_id=PortId.generate(junction_a.asset_id, "pressure_consumed"),
                    asset_id=junction_a.asset_id,
                    direction=PortDirection.CONSUMES,
                    service_type="pressure",
                    unit=KILOPASCAL,
                    nominal=Quantity(45.0, KILOPASCAL, "instantaneous"),
                    availability=1.0,
                    provenance=prov,
                ),
                ServicePort(
                    port_id=PortId.generate(pump_ab.asset_id, "water_flow"),
                    asset_id=pump_ab.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="water_flow",
                    unit=KILOPASCAL,
                    nominal=Quantity(50.0, KILOPASCAL, "instantaneous"),
                    availability=1.0,
                    provenance=prov,
                ),
                ServicePort(
                    port_id=PortId.generate(junction_b.asset_id, "pressure_consumed"),
                    asset_id=junction_b.asset_id,
                    direction=PortDirection.CONSUMES,
                    service_type="pressure",
                    unit=KILOPASCAL,
                    nominal=Quantity(40.0, KILOPASCAL, "instantaneous"),
                    availability=1.0,
                    provenance=prov,
                ),
            ]
        )

        # ---- Dependencies (ASSUMED) ----
        dep_res_junction = Dependency(
            dependency_id=DependencyId.from_source(
                "inframesh:synthetic:water", "reservoir_1:junction_a"
            ),
            supplier_asset_id=reservoir.asset_id,
            consumer_asset_id=junction_a.asset_id,
            supplier_port_id=PortId.generate(reservoir.asset_id, "pressure_service"),
            consumer_port_id=PortId.generate(junction_a.asset_id, "pressure_consumed"),
            service_type="pressure",
            unit=KILOPASCAL,
            response_function=DependencyResponse.ASSUMED_CUSTOM,
            delay_seconds=0.0,
            fail_threshold=0.3,
            restore_threshold=0.6,
            backup_endurance_hours=None,
            provenance=Provenance.ASSUMED,
        )
        dependencies.append(dep_res_junction)

        dep_pump_junction = Dependency(
            dependency_id=DependencyId.from_source(
                "inframesh:synthetic:water", "pump_ab:junction_b"
            ),
            supplier_asset_id=pump_ab.asset_id,
            consumer_asset_id=junction_b.asset_id,
            supplier_port_id=PortId.generate(pump_ab.asset_id, "water_flow"),
            consumer_port_id=PortId.generate(junction_b.asset_id, "pressure_consumed"),
            service_type="pressure",
            unit=KILOPASCAL,
            response_function=DependencyResponse.ASSUMED_CUSTOM,
            delay_seconds=60.0,
            fail_threshold=0.3,
            restore_threshold=0.6,
            backup_endurance_hours=None,
            provenance=Provenance.ASSUMED,
        )
        dependencies.append(dep_pump_junction)

        # ---- Topology ----
        topo = Topology(name="synthetic_water")
        topo.add_node(
            TopologyNode(
                node_id="topo:water:reservoir_1",
                domain=TopologyDomain.WATER,
                node_type=TopologyNodeType.RESERVOIR,
                label="Reservoir 1",
                asset_id=reservoir.asset_id.value,
            )
        )
        topo.add_node(
            TopologyNode(
                node_id="topo:water:tank_1",
                domain=TopologyDomain.WATER,
                node_type=TopologyNodeType.TANK,
                label="Tank 1",
                asset_id=tank.asset_id.value,
            )
        )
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
                edge_id="topo:water:pipe_res_a",
                from_node_id="topo:water:reservoir_1",
                to_node_id="topo:water:junction_a",
                edge_type="pipe",
                direction=EdgeDirection.DIRECTED,
                domain=TopologyDomain.WATER,
            )
        )
        topo.add_edge(
            TopologyEdge(
                edge_id="topo:water:pipe_a_b",
                from_node_id="topo:water:junction_a",
                to_node_id="topo:water:junction_b",
                edge_type="pipe",
                direction=EdgeDirection.DIRECTED,
                domain=TopologyDomain.WATER,
            )
        )

        result = AdapterResult(
            status=AdapterStatus.READY,
            assets=assets,
            ports=ports,
            dependencies=dependencies,
            topology=topo,
            solver_name="WNTR",
            solver_version=WNTR_VERSION,
            config_hash=self.config_hash(),
        )
        self.status = result.status
        self._last_result = result
        return result

    def _build_from_wntr(self, wn: Any) -> AdapterResult:
        """Build from a WNTR water network model object.

        Maps WNTR elements to canonical assets, ports and dependencies.
        """
        if not WNTR_AVAILABLE:
            raise AdapterValidationError(
                "WNTR is not installed. Cannot build from WNTR network. "
                "Install WNTR or use build_from_synthetic()."
            )

        assets: list[Asset] = []
        ports: list[ServicePort] = []
        dependencies: list[Dependency] = []
        prov = Provenance(self.config.provenance)

        # Junctions
        for jname, jnode in wn.junctions():
            asset = Asset(
                asset_id=AssetId.from_source("wntr:junction", jname),
                domain=AssetDomain.WATER,
                asset_type=AssetType.JUNCTION,
                label=jname,
                status=AssetStatus.ACTIVE,
                provenance=prov,
                properties={"elevation_m": float(jnode.elevation)},
            )
            assets.append(asset)
            ports.append(
                ServicePort(
                    port_id=PortId.generate(asset.asset_id, "pressure_consumed"),
                    asset_id=asset.asset_id,
                    direction=PortDirection.CONSUMES,
                    service_type="pressure",
                    unit=KILOPASCAL,
                    nominal=None,
                    availability=1.0,
                    provenance=prov,
                )
            )

        # Pipes
        for pname, pipe in wn.pipes():
            asset = Asset(
                asset_id=AssetId.from_source("wntr:pipe", pname),
                domain=AssetDomain.WATER,
                asset_type=AssetType.PIPE,
                label=pname,
                status=AssetStatus.ACTIVE,
                provenance=prov,
                properties={
                    "diameter_mm": float(pipe.diameter) * 1000.0,
                    "length_km": float(pipe.length) / 1000.0,
                    "roughness": float(pipe.roughness),
                },
            )
            assets.append(asset)
            ports.append(
                ServicePort(
                    port_id=PortId.generate(asset.asset_id, "flow_m3h"),
                    asset_id=asset.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="water_flow",
                    unit=KILOPASCAL,
                    nominal=None,
                    availability=1.0,
                    provenance=prov,
                )
            )

        # Pumps
        for pname, pump in wn.pumps():
            asset = Asset(
                asset_id=AssetId.from_source("wntr:pump", pname),
                domain=AssetDomain.WATER,
                asset_type=AssetType.PUMP,
                label=pname,
                status=AssetStatus.ACTIVE,
                provenance=prov,
                properties={"power_kw": 0.0, "head_m": 0.0},
            )
            assets.append(asset)
            ports.append(
                ServicePort(
                    port_id=PortId.generate(asset.asset_id, "water_flow"),
                    asset_id=asset.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="water_flow",
                    unit=KILOPASCAL,
                    nominal=None,
                    availability=1.0,
                    provenance=prov,
                )
            )

        # Tanks
        for tname, tank in wn.tanks():
            asset = Asset(
                asset_id=AssetId.from_source("wntr:tank", tname),
                domain=AssetDomain.WATER,
                asset_type=AssetType.TANK,
                label=tname,
                status=AssetStatus.ACTIVE,
                provenance=prov,
                properties={"diameter_m": 0.0, "level_m": float(tank.init_level)},
            )
            assets.append(asset)
            ports.append(
                ServicePort(
                    port_id=PortId.generate(asset.asset_id, "tank_level"),
                    asset_id=asset.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="water_level",
                    unit=KILOPASCAL,
                    nominal=None,
                    availability=1.0,
                    provenance=prov,
                )
            )

        # Reservoirs
        for rname, reservoir in wn.reservoirs():
            asset = Asset(
                asset_id=AssetId.from_source("wntr:reservoir", rname),
                domain=AssetDomain.WATER,
                asset_type=AssetType.RESERVOIR,
                label=rname,
                status=AssetStatus.ACTIVE,
                provenance=prov,
                properties={"level_m": float(reservoir.base_head)},
            )
            assets.append(asset)
            ports.append(
                ServicePort(
                    port_id=PortId.generate(asset.asset_id, "pressure_service"),
                    asset_id=asset.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="pressure",
                    unit=KILOPASCAL,
                    nominal=None,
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
            solver_name="WNTR",
            solver_version=WNTR_VERSION,
            config_hash=self.config_hash(),
        )
        self.status = result.status
        self._last_result = result
        return result

    def assess_hydraulics(
        self,
        wn: Optional[Any] = None,
        results: Optional[Any] = None,
        required_pressure_m: float = 20.0,
        max_velocity_mps: float = 3.0,
    ) -> HydraulicAssessment:
        """Assess a solved WNTR water network.

        Delegates to :func:`adapters.water.hydraulic_assessment.assess_hydraulics`
        to produce a structured, numerically-grounded assessment of
        pressure deficits, negative-pressure scope, tank levels, pump
        operating conditions and pipe velocity constraints.

        Args:
            wn: A WNTR ``WaterNetworkModel``. If None, uses the last
                network stored by ``run_hydraulics()``.
            results: Results from ``WNTRSimulator(wn).run_sim()``. If
                None, uses the last results stored by ``run_hydraulics()``.
            required_pressure_m: required pressure (gauge head) in metres.
            max_velocity_mps: pipe velocity limit in m/s.

        Returns:
            A :class:`HydraulicAssessment`.
        """
        if wn is None:
            if self._last_wn is None:
                raise AdapterValidationError(
                    "No solved network available. Call run_hydraulics() "
                    "first or pass a solved network and results."
                )
            wn = self._last_wn
        if results is None:
            if self._last_results is None:
                raise AdapterValidationError(
                    "No simulation results available. Call run_hydraulics() "
                    "first or pass a solved network and results."
                )
            results = self._last_results
        return _assess_hydraulics(
            wn,
            results,
            required_pressure_m=required_pressure_m,
            max_velocity_mps=max_velocity_mps,
        )

    def run_hydraulics(
        self,
        wn: Any,
        required_pressure_m: float = 20.0,
        max_velocity_mps: float = 3.0,
    ) -> HydraulicAssessment:
        """Run the WNTR hydraulic simulator and assess the results.

        Runs ``WNTRSimulator(wn).run_sim()`` on the supplied network,
        stores the network and results, and produces a structured
        hydraulic assessment. The assessment can be retrieved with
        :meth:`get_hydraulic_assessment`.

        Args:
            wn: A WNTR ``WaterNetworkModel`` (unsolved).
            required_pressure_m: required pressure (gauge head) in metres.
            max_velocity_mps: pipe velocity limit in m/s.

        Returns:
            A :class:`HydraulicAssessment` of the simulated network.

        Raises:
            AdapterValidationError: If WNTR is not installed.
        """
        if not WNTR_AVAILABLE:
            raise AdapterValidationError(
                "WNTR is not installed. Cannot run hydraulics. "
                "Install WNTR and re-run."
            )
        results = wntr.sim.WNTRSimulator(wn).run_sim()
        self._last_wn = wn
        self._last_results = results
        self._last_assessment = _assess_hydraulics(
            wn,
            results,
            required_pressure_m=required_pressure_m,
            max_velocity_mps=max_velocity_mps,
        )
        return self._last_assessment

    def get_hydraulic_assessment(self) -> Optional[HydraulicAssessment]:
        """Return the last hydraulic assessment, or None if not yet run."""
        return self._last_assessment

    def validate(self) -> bool:
        """Run water adapter self-validation before coupling (P2 gate).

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
                "Water adapter has not been built. Call build() first."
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
                    "Water adapter dependency graph contains a cycle "
                    "(ADR-006: MVP graph must be acyclic)"
                )

        # Validate config hash determinism.
        h1 = self.config_hash()
        h2 = self.config_hash()
        if h1 is not None and h1 != h2:
            errors.append("Water adapter config hash is not deterministic")

        if errors:
            self.status = AdapterStatus.FAILED
            raise AdapterValidationError(
                f"Water adapter validation failed: {'; '.join(errors)}"
            )

        self.status = AdapterStatus.VALIDATED
        return True
