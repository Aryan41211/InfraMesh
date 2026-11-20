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

import copy
import warnings
from dataclasses import dataclass, field, replace
from typing import Any, Optional

from inframesh.domain.asset import Asset, AssetDomain, AssetType, AssetStatus
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import (
    ConditionApplicationResult,
    ConditionLifecycleState,
    PortDirection,
    ServicePort,
)
from inframesh.domain.provenance import Provenance
from inframesh.domain.topology import (
    EdgeDirection,
    Topology,
    TopologyDomain,
    TopologyEdge,
    TopologyNode,
    TopologyNodeType,
)
from inframesh.domain.units import KILOPASCAL, Quantity

from inframesh.adapters.base import (
    AdapterResult,
    AdapterStatus,
    BaseAdapter,
    AdapterValidationError,
)
from inframesh.adapters.water.hydraulic_assessment import (
    HydraulicAssessment,
    assess_hydraulics as _assess_hydraulics,
)
from inframesh.adapters.water.solver_verification import verify_pump_status
from inframesh.simulation.subprocess_isolation import (
    SubprocessTimeoutError,
    run_solver_in_subprocess,
)

try:  # WNTR is an optional solver dependency
    import wntr  # type: ignore

    WNTR_AVAILABLE = True
    WNTR_VERSION = getattr(wntr, "__version__", "unknown")
except ImportError:  # pragma: no cover - depends on environment
    wntr = None  # type: ignore[assignment]
    WNTR_AVAILABLE = False
    WNTR_VERSION = None


def _run_wntr_simulation_in_subprocess(wn: Any) -> Any:
    """Run a WNTR simulation on ``wn`` inside a subprocess.

    Returns the results object so the caller can inspect convergence and
    hydraulic outputs.
    """
    return wntr.sim.WNTRSimulator(wn).run_sim()


def _solver_status_name(error_code: Any) -> str:
    """Return a readable WNTR result status for ``results.error_code``.

    WNTR leaves ``error_code`` unset (``None``) when a run completes and
    sets it to ``ResultsStatus.error == 0`` when a solve fails. Printing
    the raw code alone is ambiguous ("error_code=0" reads like "no
    error"), so diagnostics must name the status as well as the code.
    """
    if error_code is None:
        return "converged (WNTR leaves error_code unset on success)"
    if WNTR_AVAILABLE:
        try:
            return wntr.sim.results.ResultsStatus(int(error_code)).name
        except (TypeError, ValueError):  # pragma: no cover - defensive
            pass
    return f"unrecognised code {error_code!r}"


def _warning_messages(captured: Any) -> list[str]:
    """Return readable messages from ``warnings.catch_warnings`` records."""
    return [str(item.message) for item in captured]


def _format_solver_warnings(messages: list[str]) -> str:
    """Return a diagnostic suffix listing captured solver warnings."""
    if not messages:
        return ""
    joined = " | ".join(messages)
    return f"; solver warnings: {joined}"


@dataclass
class WaterAdapterConfig:
    """Configuration for the water adapter.

    Attributes:
        macro_step_seconds: simulation macro-step in seconds.
        reporting_timestep_hours: WNTR reporting timestep in hours.
        provenance: default provenance class for imported assets.
        demand_model: WNTR demand model (``"PDD"`` or ``"DDA"``).
        minimum_pressure_m: PDD pressure at which delivered demand is zero.
        required_pressure_m: PDD pressure at which demand is fully met.
        pressure_exponent: PDD exponent applied to the pressure ratio.
        remove_controls: remove all model controls before stepping. The
            coordinator owns pump operating conditions, so solver-native
            time controls would otherwise compete with the coupling.
        forced_link_status: link name -> ``"open"`` or ``"closed"``. Used
            to isolate a scenario pathway (for example, forcing an
            uncoupled source pump closed).
    """

    macro_step_seconds: int = 300
    reporting_timestep_hours: float = 1.0
    provenance: str = "benchmark"
    demand_model: str = "PDD"
    minimum_pressure_m: float = 0.0
    required_pressure_m: float = 20.0
    pressure_exponent: float = 0.5
    remove_controls: bool = True
    forced_link_status: dict[str, str] = field(default_factory=dict)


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
        # Solver-backed stepping state.
        self._template_wn: Optional[Any] = None
        self._tank_levels: dict[str, float] = {}
        self._pump_states: dict[str, bool] = {}
        self._link_overrides: dict[str, bool] = {}
        self._pump_link_by_asset: dict[str, str] = {}
        self._pump_link_by_name: dict[str, str] = {}
        self._junction_name_by_port: dict[PortId, str] = {}
        self._pump_port_by_name: dict[str, PortId] = {}
        self._service_availability: Optional[float] = None
        # Warnings emitted by the last WNTR solve (for example
        # non-convergence messages). Kept as solver evidence; warnings
        # are never converted into successful results.
        self._last_solver_warnings: list[str] = []

    @property
    def solver_name(self) -> str:
        return "WNTR"

    @property
    def last_solver_warnings(self) -> tuple[str, ...]:
        """Return warnings emitted by the most recent WNTR solve."""
        return tuple(self._last_solver_warnings)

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

        # Synthetic builds are not solver-backed: clear any stepping state
        # left by a previous real-network build.
        self._template_wn = None
        self._tank_levels.clear()
        self._pump_states.clear()
        self._link_overrides.clear()
        self._pump_link_by_asset.clear()
        self._pump_link_by_name.clear()
        self._junction_name_by_port.clear()
        self._pump_port_by_name.clear()
        self._service_availability = None
        self.supports_stepping = False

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

        # Solver-element maps and stepping state are rebuilt for every
        # build so a stale network cannot leak into a new model.
        self._pump_link_by_asset.clear()
        self._pump_link_by_name.clear()
        self._junction_name_by_port.clear()
        self._pump_port_by_name.clear()
        self._pump_states.clear()
        self._link_overrides.clear()
        self._service_availability = None
        self._template_wn = self._prepare_template(wn)
        self.supports_stepping = True
        self._tank_levels = {
            name: float(self._template_wn.get_node(name).init_level)
            for name in self._template_wn.tank_name_list
        }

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
            port_id = PortId.generate(asset.asset_id, "pressure_consumed")
            assets.append(asset)
            ports.append(
                ServicePort(
                    port_id=port_id,
                    asset_id=asset.asset_id,
                    direction=PortDirection.CONSUMES,
                    service_type="pressure",
                    unit=KILOPASCAL,
                    nominal=None,
                    availability=1.0,
                    provenance=prov,
                )
            )
            self._junction_name_by_port[port_id] = jname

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
            port_id = PortId.generate(asset.asset_id, "water_flow")
            assets.append(asset)
            ports.append(
                ServicePort(
                    port_id=port_id,
                    asset_id=asset.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="water_flow",
                    unit=KILOPASCAL,
                    nominal=None,
                    availability=1.0,
                    provenance=prov,
                )
            )
            self._pump_link_by_asset[asset.asset_id.value] = pname
            self._pump_link_by_name[pname] = pname
            self._pump_port_by_name[pname] = port_id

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
        results = run_solver_in_subprocess(
            _run_wntr_simulation_in_subprocess, wn, timeout=120.0
        )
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

    # ------------------------------------------------------------------
    # Coupled operation
    # ------------------------------------------------------------------

    def _prepare_template(self, wn: Any) -> Any:
        """Return a deep-copied, step-ready WNTR template.

        The caller's network is never mutated. The template removes
        solver-native controls (the coordinator owns pump states), applies
        the configured PDD demand model and timesteps, and forces any
        scenario links open or closed.
        """
        from wntr.network.elements import LinkStatus

        template = copy.deepcopy(wn)
        if self.config.remove_controls:
            for control_name in list(template.control_name_list):
                template.remove_control(control_name)
        step = int(self.config.macro_step_seconds)
        template.options.time.hydraulic_timestep = step
        template.options.time.report_timestep = step
        template.options.hydraulic.demand_model = self.config.demand_model
        template.options.hydraulic.minimum_pressure = float(
            self.config.minimum_pressure_m
        )
        template.options.hydraulic.required_pressure = float(
            self.config.required_pressure_m
        )
        template.options.hydraulic.pressure_exponent = float(
            self.config.pressure_exponent
        )
        for name, status in self.config.forced_link_status.items():
            link = template.get_link(name)
            link.initial_status = (
                LinkStatus.Open
                if str(status).strip().lower() == "open"
                else LinkStatus.Closed
            )
        return template

    def _resolve_pump_link(self, key: Any) -> Optional[str]:
        """Resolve a canonical asset id or link name to a pump link name."""
        if key is None:
            return None
        text = getattr(key, "value", None) or str(key)
        if text in self._pump_link_by_asset:
            return self._pump_link_by_asset[text]
        if text in self._pump_link_by_name:
            return self._pump_link_by_name[text]
        return None

    def apply_operating_conditions(
        self, conditions: Optional[dict[Any, Any]] = None
    ) -> None:
        """Translate pump decisions into WNTR link states.

        Each condition must expose a boolean ``enabled`` attribute (for
        example a :class:`coupling.PumpPowerDecision`). A pump is opened
        only when enabled and closed otherwise; partial power is never
        translated into partial flow.
        """
        super().apply_operating_conditions(conditions)
        consumed: set[Any] = set()
        for key, condition in self._operating_conditions.items():
            link_name = self._resolve_pump_link(key)
            if link_name is None:
                self.record_condition_result(
                    condition_key=str(key),
                    condition_type="pump_power_enabled",
                    lifecycle_state=ConditionLifecycleState.UNRESOLVED,
                    expected_state=getattr(condition, "enabled", None),
                    target_asset_id=str(key),
                    failure_reason="unknown pump link",
                    simulation_time=self.simulation_time,
                    timestep=self.timestep,
                )
                raise AdapterValidationError(
                    f"Operating condition targets unknown pump: {key!r}"
                )
            enabled = getattr(condition, "enabled", None)
            if not isinstance(enabled, bool):
                self.record_condition_result(
                    condition_key=str(key),
                    condition_type="pump_power_enabled",
                    lifecycle_state=ConditionLifecycleState.REJECTED,
                    expected_state=None,
                    actual_state=getattr(condition, "enabled", None),
                    target_asset_id=link_name,
                    failure_reason=(
                        "pump operating condition must expose a boolean "
                        f"'enabled' attribute, got {type(condition).__name__}"
                    ),
                    simulation_time=self.simulation_time,
                    timestep=self.timestep,
                )
                raise AdapterValidationError(
                    "Pump operating condition must expose a boolean "
                    f"'enabled' attribute, got {type(condition).__name__}"
                )
            self._pump_states[link_name] = enabled
            consumed.add(key)
            self.record_condition_result(
                condition_key=str(key),
                condition_type="pump_power_enabled",
                lifecycle_state=ConditionLifecycleState.APPLIED,
                expected_state=enabled,
                target_asset_id=link_name,
                simulation_time=self.simulation_time,
                timestep=self.timestep,
            )
        self._consumed_condition_keys = consumed

    def _apply_link_states(self, wn: Any) -> None:
        """Apply pump decisions and exogenous link overrides to a step."""
        from wntr.network.elements import LinkStatus

        for link_name, enabled in self._pump_states.items():
            wn.get_link(link_name).initial_status = (
                LinkStatus.Open if enabled else LinkStatus.Closed
            )
        for link_name, enabled in self._link_overrides.items():
            wn.get_link(link_name).initial_status = (
                LinkStatus.Open if enabled else LinkStatus.Closed
            )

    def _link_enabled(self, link_name: str) -> bool:
        """Return the effective service state of a link at the last step."""
        from wntr.network.elements import LinkStatus

        if link_name in self._link_overrides:
            return self._link_overrides[link_name]
        if link_name in self._pump_states:
            return self._pump_states[link_name]
        if self._template_wn is None:
            return True
        link = self._template_wn.get_link(link_name)
        return link.initial_status == LinkStatus.Open

    def _carry_tank_levels(self, wn: Any, results: Any) -> None:
        """Carry solved tank levels into the next macro step."""
        head = results.node["head"]
        last = len(head) - 1
        for tank_name in wn.tank_name_list:
            tank = wn.get_node(tank_name)
            level = float(head[tank_name].iloc[last]) - float(tank.elevation)
            self._tank_levels[tank_name] = max(
                float(tank.min_level), min(float(tank.max_level), level)
            )

    def _assess_pump_effect(
        self,
        results: Any,
        wn: Any,
        link_name: str,
        expected_enabled: bool,
    ) -> dict[str, Any]:
        """Assess the physical effect of a pump operating condition.

        Inspects the solver-reported pump flow (and head where available)
        to determine whether a hydraulic effect consistent with the
        requested state was produced.

        Zero flow does not by itself imply a disabled pump: an enabled
        pump can produce zero flow under adverse hydraulic conditions, and
        a disabled pump must produce zero flow. Flow is therefore assessed
        together with the requested state rather than treated as proof of
        enablement or disablement.

        Returns a dict with keys ``verified`` (bool) and ``measure``
        (mapping of hydraulic measurements, possibly empty).
        """
        measure: dict[str, Any] = {}
        verified = False

        try:
            flowrate = results.link["flowrate"]
        except (AttributeError, KeyError, TypeError):
            flowrate = None

        if flowrate is not None and link_name in flowrate.columns:
            series = flowrate[link_name]
            max_flow = float(series.abs().max())
            mean_flow = float(series.mean())
            measure["pump_flow_max_m3s"] = round(max_flow, 6)
            measure["pump_flow_mean_m3s"] = round(mean_flow, 6)
            # A disabled pump must produce zero flow; an enabled pump may
            # produce zero flow due to hydraulic conditions, so enablement
            # is never disproved by zero flow alone.
            if not expected_enabled:
                verified = max_flow < 1e-6
            else:
                # Enabled and the solver produced a valid flow reading:
                # the pump was hydraulically represented. Zero flow is a
                # legitimate hydraulic outcome, not a missing effect.
                verified = True

        try:
            setting = results.link["setting"]
        except (AttributeError, KeyError, TypeError):
            setting = None
        if (
            setting is not None
            and link_name in setting.columns
            and len(setting[link_name]) > 0
        ):
            measure["pump_setting"] = round(
                float(setting[link_name].iloc[-1]), 6
            )

        return {"verified": verified, "measure": measure}

    def _refresh_service(
        self,
        simulation_time: float,
        macro_step_seconds: int,
        wn: Any,
        results: Any,
    ) -> None:
        """Update domain service availability and canonical port availability.

        System service is the solver's delivered demand divided by the
        demand required at the end of the step. It is a solver output, not
        a synthetic pressure model. Junction port availability is binary:
        a junction is available only when its solved pressure meets the
        configured required pressure.
        """
        result = self._last_result
        if result is None:
            return
        junction_names = list(wn.junction_name_list)
        last = len(results.node["demand"]) - 1
        delivered = float(
            results.node["demand"][junction_names].iloc[last].sum()
        )
        required = sum(
            float(wn.get_node(name).demand_timeseries_list.at(
                simulation_time + macro_step_seconds
            ))
            for name in junction_names
        )
        self._service_availability = (
            min(1.0, delivered / required) if required > 0.0 else 1.0
        )

        pressure = results.node["pressure"]
        availability: dict[PortId, float] = {}
        for port_id, junction_name in self._junction_name_by_port.items():
            value = float(pressure[junction_name].iloc[last])
            availability[port_id] = (
                1.0 if value >= self.config.required_pressure_m else 0.0
            )
        for link_name, port_id in self._pump_port_by_name.items():
            availability[port_id] = 1.0 if self._link_enabled(link_name) else 0.0

        result.ports = [
            replace(port, availability=availability[port.port_id])
            if port.port_id in availability
            else port
            for port in result.ports
        ]

    def handle_event(self, event: Any) -> None:
        """Apply a water disruption or repair event to a link.

        Adapters do not import the simulation package, so the event type is
        compared by its string value. Only pump and pipe outages are
        supported.
        """
        event_type = getattr(getattr(event, "event_type", None), "value", None)
        if event_type not in ("water_disruption", "repair_complete"):
            return
        if self._template_wn is None:
            raise AdapterValidationError(
                "No WNTR template available. Call build(wn) first."
            )
        parameters = getattr(event, "parameters", None) or {}
        element_type = parameters.get("element_type")
        if element_type not in ("pump", "pipe"):
            raise AdapterValidationError(
                "Water adapter only supports pump/pipe events, got "
                f"element_type={element_type!r} for event "
                f"{getattr(event, 'event_id', '?')}"
            )
        link_name = parameters.get("element_key")
        if link_name is None:
            link_name = parameters.get("element_index")
        if link_name is None or str(link_name) not in self._template_wn.link_name_list:
            raise AdapterValidationError(
                f"Unknown water link in event: {link_name!r}"
            )
        self._link_overrides[str(link_name)] = event_type == "repair_complete"

    def step(
        self,
        simulation_time: float,
        macro_step_seconds: int,
        conditions: Optional[dict[Any, Any]] = None,
    ) -> Optional[AdapterResult]:
        """Solve one water macro step from a fresh template copy.

        Each step runs a one-step WNTR simulation with the carried tank
        levels, the configured demand pattern offset and the current pump
        states. Running from a deep copy avoids WNTR's dry-out
        re-simulation limitation and makes post-repair recovery explicit.

        Args:
            simulation_time: start of the macro step in seconds.
            macro_step_seconds: macro-step duration in seconds.
            conditions: optional pump operating conditions for this step.

        Returns:
            The updated :class:`AdapterResult`.

        Raises:
            AdapterValidationError: if WNTR is unavailable, no template
                was built, or the simulation fails.
        """
        # Delegate to base class step() to reset condition tracking,
        # record simulation time/timestep, and apply operating conditions.
        super().step(simulation_time, macro_step_seconds, conditions)
        if not WNTR_AVAILABLE:
            raise AdapterValidationError(
                "WNTR is not installed. Cannot run hydraulics."
            )
        if self._template_wn is None:
            raise AdapterValidationError(
                "No WNTR template available. Call build(wn) first."
            )

        wn = copy.deepcopy(self._template_wn)
        step = int(macro_step_seconds)
        wn.options.time.duration = step
        wn.options.time.report_start = 0
        wn.options.time.pattern_start = float(simulation_time)
        wn.options.time.report_timestep = step
        wn.options.time.hydraulic_timestep = step
        for tank_name, level in self._tank_levels.items():
            wn.get_node(tank_name).init_level = level
        self._apply_link_states(wn)

        with warnings.catch_warnings(record=True) as captured:
            # Capture WNTR non-convergence warnings instead of dropping
            # them: they carry the solver's own explanation for the
            # failure and are the primary evidence for classifying it.
            warnings.simplefilter("always")
            try:
                results = run_solver_in_subprocess(
                    _run_wntr_simulation_in_subprocess, wn, timeout=120.0
                )
            except SubprocessTimeoutError:
                self._last_solver_warnings = _warning_messages(captured)
                detail = _format_solver_warnings(self._last_solver_warnings)
                raise AdapterValidationError(
                    f"WNTR simulation timed out at t={simulation_time}"
                    f"{detail}"
                )
            except Exception as exc:
                self._last_solver_warnings = _warning_messages(captured)
                detail = _format_solver_warnings(self._last_solver_warnings)
                raise AdapterValidationError(
                    f"WNTR simulation failed at t={simulation_time}: {exc}"
                    f"{detail}"
                ) from exc
        self._last_solver_warnings = _warning_messages(captured)

        # A WNTR run that cannot converge can still return a result object
        # with zero rows. Verification, tank carry-over and service scoring
        # all read the last row, so an empty result must be rejected here
        # explicitly instead of failing later with an opaque pandas
        # IndexError.
        error_code = getattr(results, "error_code", None)
        try:
            demand_rows = len(results.node["demand"])
        except (AttributeError, KeyError, TypeError):
            demand_rows = 0
        if demand_rows == 0:
            detail = _format_solver_warnings(self._last_solver_warnings)
            raise AdapterValidationError(
                "WNTR returned no hydraulic results at t="
                f"{simulation_time} (error_code={error_code}, "
                f"status={_solver_status_name(error_code)}); no service state "
                f"can be derived for this macro step.{detail}"
            )

        # A WNTR run that fails part-way through the macro step can return
        # the rows solved before the failure. Those rows describe the start
        # of the step, not its end, so carrying the last row forward would
        # silently continue from a stale state and score the wrong demand.
        # Only a complete, converged step (last solved offset == step) is a
        # valid service state.
        try:
            solved_times = list(results.time)
        except (AttributeError, TypeError):  # pragma: no cover - defensive
            solved_times = []
        last_solved_offset = float(solved_times[-1]) if solved_times else None
        step_complete = (
            error_code is None
            and last_solved_offset is not None
            and abs(last_solved_offset - float(step)) < 1e-6
        )
        if not step_complete:
            detail = _format_solver_warnings(self._last_solver_warnings)
            raise AdapterValidationError(
                "WNTR did not complete the macro step at t="
                f"{simulation_time}: error_code={error_code} "
                f"(status={_solver_status_name(error_code)}), rows="
                f"{demand_rows}, last solved offset="
                f"{last_solved_offset!r}, expected offset={float(step)}. "
                "Partial-step results are not a valid end-of-step service "
                f"state.{detail}"
            )

        # Genuine solver-result verification: compare the time-indexed
        # solver output against the requested operating condition. The
        # configured ``initial_status`` (Level 3) is verified separately
        # from the solver-reported status (Level 4), and a missing or
        # failed solver result is never treated as successful verification.
        from wntr.network.elements import LinkStatus

        # Replace each APPLIED condition result with its final
        # verification outcome so there is exactly one result per
        # condition per macro step.
        for index in range(len(self._applied_condition_results)):
            result = self._applied_condition_results[index]
            if result.lifecycle_state != ConditionLifecycleState.APPLIED:
                continue
            link_name = result.target_asset_id
            if link_name is None:
                continue
            expected_enabled = bool(result.expected_state)

            # Level 3 - configuration verification: confirm the configured
            # initial_status matches the expected state. This is model
            # configuration, not solver output.
            configuration_enabled = None
            try:
                link = wn.get_link(link_name)
                configuration_enabled = (
                    link.initial_status == LinkStatus.Open
                )
            except KeyError:
                configuration_enabled = None
            configuration_verified = (
                configuration_enabled is not None
                and configuration_enabled == expected_enabled
            )

            # Level 4 - solver-result verification: compare the genuine,
            # time-indexed solver status against the expected state.
            svr = verify_pump_status(
                results=results,
                wn=wn,
                link_name=link_name,
                expected_enabled=expected_enabled,
                simulation_time=self.simulation_time,
                timestep=self.timestep,
                configuration_state=configuration_enabled,
                solver_error_code=error_code,
            )

            if svr.lifecycle_state == ConditionLifecycleState.SOLVER_FAILED:
                final_state = ConditionLifecycleState.SOLVER_FAILED
                final_level = 2
                observed = configuration_enabled
            elif svr.lifecycle_state == ConditionLifecycleState.RESULT_UNAVAILABLE:
                final_state = ConditionLifecycleState.RESULT_UNAVAILABLE
                final_level = 3 if configuration_verified else 2
                observed = configuration_enabled
            elif svr.verification_passed:
                final_state = ConditionLifecycleState.VERIFIED
                final_level = 4
                observed = svr.solver_state
            else:
                final_state = ConditionLifecycleState.VERIFICATION_FAILED
                final_level = 3 if configuration_verified else 2
                observed = svr.solver_state

            # Level 5 - physical-effect assessment: inspect hydraulic
            # outputs (pump flow/head) for the target link. Zero flow does
            # not by itself imply a disabled pump; it is assessed together
            # with the requested state.
            effect = self._assess_pump_effect(
                results, wn, link_name, expected_enabled
            )

            self._applied_condition_results[index] = ConditionApplicationResult(
                condition_key=result.condition_key,
                source_asset_id=result.source_asset_id,
                target_asset_id=result.target_asset_id,
                condition_type=result.condition_type,
                expected_state=result.expected_state,
                configuration_state=configuration_enabled,
                solver_state=svr.solver_state,
                actual_state=observed,
                lifecycle_state=final_state,
                verification_level=final_level,
                failure_reason=svr.failure_reason or result.failure_reason,
                solver_executed=svr.solver_executed,
                solver_error_code=svr.solver_error_code,
                effect_verified=effect["verified"],
                effect_measure=effect["measure"],
                simulation_time=result.simulation_time,
                timestep=result.timestep,
            )

        self._last_wn = wn
        self._last_results = results
        self._last_assessment = _assess_hydraulics(
            wn,
            results,
            required_pressure_m=self.config.required_pressure_m,
            max_velocity_mps=3.0,
        )
        self._carry_tank_levels(wn, results)
        self._refresh_service(simulation_time, macro_step_seconds, wn, results)
        return self._last_result

    def service_availability(self) -> Optional[float]:
        """Return delivered demand divided by required demand."""
        return self._service_availability

    def checkpoint(self) -> dict[str, Any]:
        """Create a serializable checkpoint of the water adapter state.

        Captures simulation time, timestep, tank levels, pump states,
        link overrides, and service availability. The checkpoint can be
        passed to :meth:`restore_from_checkpoint` to resume stepping
        from this point.

        Returns:
            A dictionary containing the serializable adapter state.
        """
        return {
            "simulation_time": self._simulation_time,
            "timestep": self._timestep,
            "tank_levels": dict(self._tank_levels),
            "pump_states": dict(self._pump_states),
            "link_overrides": dict(self._link_overrides),
            "service_availability": self._service_availability,
        }

    def restore_from_checkpoint(self, checkpoint: dict[str, Any]) -> None:
        """Restore adapter state from a checkpoint.

        Restores simulation time, timestep, tank levels, pump states,
        link overrides, and service availability from a checkpoint
        produced by :meth:`checkpoint`.

        Args:
            checkpoint: A checkpoint dictionary produced by
                :meth:`checkpoint`.
        """
        self._simulation_time = float(checkpoint.get("simulation_time", 0.0))
        self._timestep = int(checkpoint.get("timestep", 0))
        self._tank_levels = dict(checkpoint.get("tank_levels", {}))
        self._pump_states = dict(checkpoint.get("pump_states", {}))
        self._link_overrides = dict(checkpoint.get("link_overrides", {}))
        self._service_availability = checkpoint.get("service_availability")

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
