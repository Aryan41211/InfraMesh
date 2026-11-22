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

import math
import time
from dataclasses import dataclass, replace
from typing import Any, Optional

from inframesh.domain.asset import Asset, AssetDomain, AssetType, AssetStatus
from inframesh.domain.dependency import Dependency
from inframesh.domain.dependency import DependencyResponse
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
from inframesh.domain.units import KILOWATT, MEGAWATT, PU, Quantity

from inframesh.adapters.base import (
    AdapterResult,
    AdapterStatus,
    BaseAdapter,
    AdapterValidationError,
)
from inframesh.adapters.power.flow_assessment import (
    PowerFlowAssessment,
    assess_power_flow as _assess_power_flow,
)
from inframesh.simulation.subprocess_isolation import (
    SubprocessTimeoutError,
    run_solver_in_subprocess,
)

class PowerSolverError(AdapterValidationError):
    """Power-flow failure carrying a machine-readable category.

    Categories distinguish solver availability, timeouts, solver exceptions,
    non-convergence and malformed results. They never imply that a failed
    run produced usable service data.
    """

    def __init__(self, category: str, message: str) -> None:
        super().__init__(message)
        self.category = category


try:  # pandapower is an optional solver dependency
    import pandapower as pp  # type: ignore

    PANDAPOWER_AVAILABLE = True
    PANDAPOWER_VERSION = getattr(pp, "__version__", "unknown")
except ImportError:  # pragma: no cover - depends on environment
    pp = None  # type: ignore[assignment]
    PANDAPOWER_AVAILABLE = False
    PANDAPOWER_VERSION = None


def _run_power_flow_in_subprocess(net: Any) -> Any:
    """Run pandapower power flow on ``net`` inside a subprocess.

    Returns the solved network so the caller can replace its local
    reference with the solver-updated object.
    """
    pp.runpp(net)
    return net


def _element_key(name: Any, index: int) -> str:
    """Return a stable source key for a pandapower element.

    Pandapower elements are not required to have names. Using ``str(name)``
    directly would collapse every unnamed element to the same key and
    produce duplicate canonical asset IDs. Named elements keep their name;
    unnamed or blank elements fall back to their solver index.
    """
    if name is None:
        return f"idx:{index}"
    text = str(name).strip()
    if not text or text.lower() == "nan":
        return f"idx:{index}"
    return text


def _element_label(name: Any, prefix: str, index: int) -> str:
    """Return a human-readable label for a pandapower element."""
    key = _element_key(name, index)
    if key.startswith("idx:"):
        return f"{prefix}_{index}"
    return key


# A bus counts as available only when its solved voltage is defined and
# inside this band. Availability is deliberately binary: a voltage sag is
# not evidence of a proportional power supply.
VOLTAGE_AVAILABILITY_MIN = 0.90
VOLTAGE_AVAILABILITY_MAX = 1.10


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
        # Solver-element -> canonical port maps populated by build().
        self._bus_port_by_index: dict[int, PortId] = {}
        self._bus_index_by_port: dict[PortId, int] = {}
        self._line_index_by_asset: dict[str, int] = {}
        self._line_index_by_port: dict[PortId, int] = {}
        self._gen_index_by_port: dict[PortId, int] = {}
        self._load_index_by_port: dict[PortId, int] = {}
        self._service_availability: Optional[float] = None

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

        # Synthetic builds are not solver-backed: clear any stepping state
        # left by a previous real-network build.
        self._last_net = None
        self._service_availability = None
        self.supports_stepping = False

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

        # Solver-element maps are rebuilt for every build so a stale
        # network can never leak element indices into a new model.
        self._bus_port_by_index.clear()
        self._bus_index_by_port.clear()
        self._line_index_by_asset.clear()
        self._line_index_by_port.clear()
        self._gen_index_by_port.clear()
        self._load_index_by_port.clear()
        self._service_availability = None
        self._last_net = net
        self.supports_stepping = True

        # Buses
        for bus_index, bus in net.bus.iterrows():
            key = _element_key(bus.name, bus_index)
            asset = Asset(
                asset_id=AssetId.from_source("pandapower:bus", key),
                domain=AssetDomain.POWER,
                asset_type=AssetType.BUS,
                label=_element_label(bus.name, "bus", bus_index),
                status=AssetStatus.ACTIVE,
                provenance=prov,
                properties={
                    "nominal_voltage_kv": float(bus.get(
                        "vn_kv", self.config.base_voltage_kv
                    )),
                },
            )
            port_id = PortId.generate(asset.asset_id, "power_available")
            assets.append(asset)
            ports.append(
                ServicePort(
                    port_id=port_id,
                    asset_id=asset.asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="power",
                    unit=KILOWATT,
                    nominal=None,
                    availability=1.0,
                    provenance=prov,
                )
            )
            self._bus_port_by_index[int(bus_index)] = port_id
            self._bus_index_by_port[port_id] = int(bus_index)

        # Lines
        if self.config.include_lines and "line" in net:
            for line_index, line in net.line.iterrows():
                key = _element_key(line.name, line_index)
                asset = Asset(
                    asset_id=AssetId.from_source("pandapower:line", key),
                    domain=AssetDomain.POWER,
                    asset_type=AssetType.LINE,
                    label=_element_label(line.name, "line", line_index),
                    status=AssetStatus.ACTIVE,
                    provenance=prov,
                    properties={
                        "length_km": float(line.get("length_km", 0.0)),
                        "impedance": float(line.get("r_ohm_per_km", 0.0)),
                    },
                )
                port_id = PortId.generate(asset.asset_id, "line_loading_percent")
                assets.append(asset)
                ports.append(
                    ServicePort(
                        port_id=port_id,
                        asset_id=asset.asset_id,
                        direction=PortDirection.PROVIDES,
                        service_type="power",
                        unit=PU,
                        nominal=Quantity(100.0, PU, "instantaneous"),
                        availability=1.0,
                        provenance=prov,
                    )
                )
                self._line_index_by_asset[key] = int(line_index)
                self._line_index_by_port[port_id] = int(line_index)

        # Generators
        if "gen" in net:
            for gen_index, gen in net.gen.iterrows():
                key = _element_key(gen.name, gen_index)
                asset = Asset(
                    asset_id=AssetId.from_source("pandapower:gen", key),
                    domain=AssetDomain.POWER,
                    asset_type=AssetType.GENERATOR,
                    label=_element_label(gen.name, "gen", gen_index),
                    status=AssetStatus.ACTIVE,
                    provenance=prov,
                    properties={"capacity_mw": float(gen.get("p_mw", 0.0))},
                )
                port_id = PortId.generate(asset.asset_id, "supply_mw")
                assets.append(asset)
                ports.append(
                    ServicePort(
                        port_id=port_id,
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
                self._gen_index_by_port[port_id] = int(gen_index)

        # Loads
        if "load" in net:
            for load_index, load in net.load.iterrows():
                key = _element_key(load.name, load_index)
                asset = Asset(
                    asset_id=AssetId.from_source("pandapower:load", key),
                    domain=AssetDomain.POWER,
                    asset_type=AssetType.LOAD,
                    label=_element_label(load.name, "load", load_index),
                    status=AssetStatus.ACTIVE,
                    provenance=prov,
                    properties={"demand_mw": float(load.get("p_mw", 0.0))},
                )
                port_id = PortId.generate(asset.asset_id, "demand_mw")
                assets.append(asset)
                ports.append(
                    ServicePort(
                        port_id=port_id,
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
                self._load_index_by_port[port_id] = int(load_index)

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
            AdapterValidationError: If pandapower is not installed, raises,
                returns a non-converged solution, or produces an invalid
                result structure.
        """
        if not PANDAPOWER_AVAILABLE:
            raise PowerSolverError(
                "solver_unavailable",
                "pandapower is not installed. Cannot run power flow. "
                "Install pandapower and re-run.",
            )
        started_at = time.perf_counter()
        try:
            pp.runpp(net)
        except Exception as exc:
            raise PowerSolverError(
                "solver_failed", f"pandapower power flow failed: {exc}"
            ) from exc
        assessment = _assess_power_flow(net)
        assessment.step_duration_seconds = time.perf_counter() - started_at
        self._last_net = net
        self._last_assessment = assessment
        if not assessment.result_verified:
            reason = (
                assessment.invalid_result_reason
                or assessment.error_message
                or "unknown verification failure"
            )
            category = (
                "non_convergence"
                if assessment.invalid_result_reason == "non_convergence"
                else "invalid_result"
            )
            raise PowerSolverError(
                category,
                f"pandapower power flow result not verified: {reason}",
            )
        return assessment

    def get_power_flow_assessment(self) -> Optional[PowerFlowAssessment]:
        """Return the last power-flow assessment, or None if not yet run."""
        return self._last_assessment

    # ------------------------------------------------------------------
    # Coupled operation
    # ------------------------------------------------------------------

    def bus_power_port(self, bus_index: int) -> Optional[PortId]:
        """Return the ``power_available`` port of a pandapower bus.

        Args:
            bus_index: pandapower bus index.

        Returns:
            The canonical port identifier, or None if the index is unknown.
        """
        return self._bus_port_by_index.get(int(bus_index))

    def bus_index_for_port(self, port_id: PortId) -> Optional[int]:
        """Return the pandapower bus index behind a canonical port."""
        return self._bus_index_by_port.get(port_id)

    def line_index_for_asset(self, line: Any) -> Optional[int]:
        """Return the pandapower line index for a source key or index."""
        return self._resolve_line_index(line, required=False)

    def set_line_in_service(self, line: Any, in_service: bool) -> None:
        """Take a line out of service or restore it.

        This is the only network mutation exposed to the coordinator: an
        exogenous disruption or repair changes the line's ``in_service``
        flag, and the next :meth:`step` resolves the consequence.

        Args:
            line: line source key (name) or pandapower line index.
            in_service: desired service state.

        Raises:
            AdapterValidationError: if no network is loaded or the line is
                unknown.
        """
        if self._last_net is None:
            raise AdapterValidationError(
                "No pandapower network available. Call build(net) first."
            )
        index = self._resolve_line_index(line)
        self._last_net.line.at[index, "in_service"] = bool(in_service)

    def _resolve_line_index(
        self, line: Any, required: bool = True
    ) -> Optional[int]:
        """Resolve a line source key or index to a pandapower index."""
        if self._last_net is None:
            if required:
                raise AdapterValidationError(
                    "No pandapower network available. Call build(net) first."
                )
            return None
        key = str(line)
        if key in self._line_index_by_asset:
            return self._line_index_by_asset[key]
        try:
            index = int(key)
        except (TypeError, ValueError):
            index = None
        if index is not None and index in self._last_net.line.index:
            return index
        if required:
            raise AdapterValidationError(f"Unknown line: {line!r}")
        return None

    def handle_event(self, event: Any) -> None:
        """Apply a power disruption or repair event to the network.

        Adapters do not import the simulation package, so the event type is
        compared by its string value. Only line outages are supported: a
        disruption sets ``in_service = False`` and a repair sets it back
        to True.
        """
        event_type = getattr(getattr(event, "event_type", None), "value", None)
        if event_type not in ("power_disruption", "repair_complete"):
            return
        parameters = getattr(event, "parameters", None) or {}
        element_type = parameters.get("element_type")
        if element_type != "line":
            raise AdapterValidationError(
                "Power adapter only supports line events, got "
                f"element_type={element_type!r} for event "
                f"{getattr(event, 'event_id', '?')}"
            )
        line = parameters.get("element_key")
        if line is None:
            line = parameters.get("element_index")
        if line is None:
            raise AdapterValidationError(
                "Power line event requires parameters['element_key'] or "
                "parameters['element_index']"
            )
        self.set_line_in_service(
            line, in_service=event_type == "repair_complete"
        )

    def step(
        self,
        simulation_time: float,
        macro_step_seconds: int,
        conditions: Optional[dict[Any, Any]] = None,
    ) -> Optional[AdapterResult]:
        """Solve one power-flow step and refresh canonical availability.

        The coordinator owns macro-time. This adapter only solves the
        network state at the requested boundary and updates the
        availability of its canonical ports. Bus availability is binary:
        a bus is available only when its voltage is defined and inside
        the +/-10% band. A voltage sag is never converted into a partial
        power availability fraction.

        Args:
            simulation_time: start of the macro step in seconds.
            macro_step_seconds: macro-step duration in seconds.
            conditions: optional operating conditions for this step.

        Returns:
            The updated :class:`AdapterResult`.

        Raises:
            AdapterValidationError: if pandapower is unavailable, no
                network was built, or the power flow fails.
        """
        # Advance the coordinator-owned clock and reset per-step condition
        # tracking before solving. Without this, the adapter's recorded
        # simulation_time/timestep remain stale after a coupled step.
        super().step(simulation_time, macro_step_seconds, conditions)
        if not PANDAPOWER_AVAILABLE:
            raise PowerSolverError(
                "solver_unavailable",
                "pandapower is not installed. Cannot run power flow.",
            )
        if self._last_net is None:
            raise PowerSolverError(
                "network_unavailable",
                "No pandapower network available. Call build(net) or "
                "run_power_flow(net) first.",
            )
        started_at = time.perf_counter()
        try:
            self._last_net = run_solver_in_subprocess(
                _run_power_flow_in_subprocess, self._last_net, timeout=120.0
            )
        except SubprocessTimeoutError as exc:
            raise PowerSolverError(
                "solver_timeout",
                f"pandapower power flow timed out at t={simulation_time}",
            ) from exc
        except Exception as exc:
            raise PowerSolverError(
                "solver_failed",
                f"pandapower power flow failed at t={simulation_time}: {exc}",
            ) from exc
        assessment = _assess_power_flow(self._last_net)
        assessment.step_duration_seconds = time.perf_counter() - started_at
        self._last_assessment = assessment
        # A solver exit code or exception is not the only failure mode:
        # ``converged`` can be stale and results can be malformed. Neither
        # may be converted into healthy service availability.
        if not assessment.result_verified:
            reason = (
                assessment.invalid_result_reason
                or assessment.error_message
                or "unknown verification failure"
            )
            category = (
                "non_convergence"
                if assessment.invalid_result_reason == "non_convergence"
                else "invalid_result"
            )
            raise PowerSolverError(
                category,
                f"power flow result not verified at t={simulation_time}: "
                f"{reason}",
            )
        self._refresh_port_availability()
        return self._last_result

    def service_availability(self) -> Optional[float]:
        """Return the fraction of buses served inside the voltage band."""
        return self._service_availability

    def _refresh_port_availability(self) -> None:
        """Update canonical port availability from the solved network."""
        result = self._last_result
        net = self._last_net
        if result is None or net is None:
            return

        vm_pu = None
        if "res_bus" in net and "vm_pu" in net.res_bus:
            vm_pu = net.res_bus["vm_pu"]
        line_in_service = None
        if "line" in net and "in_service" in net.line:
            line_in_service = net.line["in_service"]

        availability: dict[PortId, float] = {}
        for index, port_id in self._bus_port_by_index.items():
            voltage = None
            if vm_pu is not None and index in vm_pu.index:
                voltage = float(vm_pu.loc[index])
            served = (
                voltage is not None
                and not math.isnan(voltage)
                and VOLTAGE_AVAILABILITY_MIN <= voltage <= VOLTAGE_AVAILABILITY_MAX
            )
            availability[port_id] = 1.0 if served else 0.0

        for port_id, index in self._line_index_by_port.items():
            served = True
            if line_in_service is not None and index in line_in_service.index:
                served = bool(line_in_service.loc[index])
            availability[port_id] = 1.0 if served else 0.0

        result.ports = [
            replace(port, availability=availability[port.port_id])
            if port.port_id in availability
            else port
            for port in result.ports
        ]

        bus_values = [availability[p] for p in self._bus_port_by_index.values()]
        self._service_availability = (
            sum(bus_values) / len(bus_values) if bus_values else None
        )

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

    # ------------------------------------------------------------------
    # Checkpoint / restore
    # ------------------------------------------------------------------

    def checkpoint(self) -> dict[str, Any]:
        """Create a serializable checkpoint of the power adapter state.

        Captures the mutable simulation state needed to resume stepping
        from this point: line in_service statuses (which change during
        disruptions/repairs), service availability, and the last
        assessment. The pandapower network object itself is not
        serialized; instead the line service flags are captured so the
        network can be deterministically reconstructed on restore.

        Returns:
            A dictionary containing the serializable adapter state.
        """
        line_in_service: dict[str, bool] = {}
        net = self._last_net
        if net is not None and "line" in net:
            try:
                for idx in net.line.index:
                    line_in_service[str(idx)] = bool(
                        net.line.at[idx, "in_service"]
                    )
            except Exception:  # pragma: no cover - defensive
                line_in_service = {}

        return {
            "simulation_time": self._simulation_time,
            "timestep": self._timestep,
            "line_in_service": line_in_service,
            "service_availability": self._service_availability,
            "supports_stepping": self.supports_stepping,
        }

    def restore_from_checkpoint(self, checkpoint: dict[str, Any]) -> None:
        """Restore power adapter state from a checkpoint.

        Re-applies the captured line in_service statuses to the pandapower
        network so that stepping can resume from the captured point.
        Restores service availability and stepping metadata.

        Args:
            checkpoint: A checkpoint dictionary produced by
                :meth:`checkpoint`.

        Raises:
            ValueError: if the checkpoint is missing required fields or
                references an unknown line index.
        """
        required = {"simulation_time", "timestep", "line_in_service"}
        missing = required - set(checkpoint.keys())
        if missing:
            raise ValueError(
                f"Checkpoint missing required fields: {sorted(missing)}"
            )

        self._simulation_time = float(checkpoint["simulation_time"])
        self._timestep = int(checkpoint["timestep"])
        self._service_availability = checkpoint.get("service_availability")
        self.supports_stepping = bool(
            checkpoint.get("supports_stepping", False)
        )

        net = self._last_net
        if net is None:
            # No network to restore into; state is recorded but cannot be
            # re-applied until build() is called with a network.
            return

        line_in_service = checkpoint.get("line_in_service", {})
        for idx_str, in_service in line_in_service.items():
            try:
                idx = int(idx_str)
            except (TypeError, ValueError):
                continue
            if idx not in net.line.index:
                raise ValueError(
                    f"Checkpoint references unknown line index {idx!r}"
                )
            net.line.at[idx, "in_service"] = bool(in_service)

