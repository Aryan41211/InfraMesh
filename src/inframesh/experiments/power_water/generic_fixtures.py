"""Generic experiment framework for benchmark-generalizable power->water cascades.

Parameterized network builders decouple the experiment logic from any
specific benchmark. The same runner works with IEEE 14-bus, IEEE 30-bus,
IEEE 118-bus, WNTR Net1, Net2, Net3, Net6, or any other network that can be
constructed by the provided builders.

No fixture-specific logic is embedded here: bus index, line index, pump
label, and network constructors are all supplied by the caller via
:class:`BenchmarkSetup`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Optional

import pandapower as pp
import wntr

from inframesh.adapters.power import PowerAdapter
from inframesh.adapters.water import WaterAdapter, WaterAdapterConfig
from inframesh.coupling import CouplingPortPair, PumpPowerCoupling, PumpRating
from inframesh.domain.ids import PortId
from inframesh.domain.provenance import Provenance

from ..benchmark_registry import BENCHMARKS, BenchmarkProvenance
from .config import ExperimentConfig


# ---------------------------------------------------------------------------
# Benchmark setup
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PumpMapping:
    """Mapping of one water pump to one electrical supply bus.

    Attributes:
        bus_index: pandapower bus index supplying this pump.
        pump_label: label of the water pump asset to couple.
        coupling_id: stable identifier for this pump's coupling.
        pump_hydraulic_kw: rated hydraulic power of the coupled pump (kW).
        pump_flow_m3s: design flow of the coupled pump (m^3/s).
        pump_head_m: design head gain of the coupled pump (m).
    """

    bus_index: int
    pump_label: str
    coupling_id: str
    pump_hydraulic_kw: float
    pump_flow_m3s: float
    pump_head_m: float


@dataclass(frozen=True)
class BenchmarkSetup:
    """Complete specification for one benchmark experiment configuration.

    Attributes:
        power_benchmark: provenance record for the power network.
        water_benchmark: provenance record for the water network.
        build_power: callable(config) -> (pandapowerNet, PowerAdapter).
        build_water: callable(config) -> WaterAdapter.
        line_index: pandapower line index whose removal creates the
            power-to-water dependency (single outage for all pumps).
        pump_mappings: list of pump-to-bus coupling mappings. Each mapping
            defines one pump coupled to one electrical bus.
    """

    power_benchmark: BenchmarkProvenance
    water_benchmark: BenchmarkProvenance
    build_power: Callable[[ExperimentConfig], tuple[pp.pandapowerNet, PowerAdapter]]
    build_water: Callable[[ExperimentConfig], WaterAdapter]
    line_index: int
    pump_mappings: list[PumpMapping]


# ---------------------------------------------------------------------------
# Network builders
# ---------------------------------------------------------------------------


def build_power_network_generic(
    config: ExperimentConfig,
    net_constructor: Callable[[], pp.pandapowerNet],
    bus_index: int,
) -> tuple[pp.pandapowerNet, PowerAdapter]:
    """Build a pandapower network with a pump load on the specified bus.

    Args:
        config: experiment configuration.
        net_constructor: callable returning a pandapower network (e.g.
            ``pp.networks.case14`` or ``pp.networks.case30``).
        bus_index: pandapower bus index carrying the pump load.

    Returns:
        The pandapower network and a built, validated power adapter.

    Raises:
        ValueError: if the bus index is not in the network.
    """
    net = net_constructor()
    pp.create_load(
        net,
        bus=bus_index,
        p_mw=config.pump_load_kw / 1000.0,
        q_mvar=config.pump_load_kvar / 1000.0,
        name="pump_load",
    )

    adapter = PowerAdapter()
    adapter.build(net)
    adapter.validate()
    return net, adapter


def build_water_network_generic(
    config: ExperimentConfig,
    inp_path: str,
    forced_pump_closed: Optional[dict[str, str]] = None,
) -> WaterAdapter:
    """Build a WNTR water network from an EPANET .inp file.

    Args:
        config: experiment configuration.
        inp_path: path to the EPANET .inp file.
        forced_pump_closed: mapping of pump link ID -> status to force
            closed (e.g. {"10": "closed"} for Net3 pump 10).

    Returns:
        A built, validated water adapter backed by a deep-copied template.
    """
    wn = wntr.network.WaterNetworkModel(inp_path)

    adapter = WaterAdapter(
        WaterAdapterConfig(
            macro_step_seconds=config.macro_step_seconds,
            reporting_timestep_hours=1.0,
            provenance=config.provenance,
            demand_model=config.demand_model,
            minimum_pressure_m=config.minimum_pressure_m,
            required_pressure_m=config.required_pressure_m,
            pressure_exponent=config.pressure_exponent,
            remove_controls=config.remove_water_controls,
            forced_link_status=forced_pump_closed or {},
        )
    )
    adapter.build(wn)
    adapter.validate()
    return adapter


def build_couplings_generic(
    power: PowerAdapter,
    water: WaterAdapter,
    config: ExperimentConfig,
    pump_mappings: list[PumpMapping],
) -> list[PumpPowerCoupling]:
    """Build typed electricity->water pump couplings for any benchmark.

    Each mapping defines one pump coupled to one electrical bus. All
    couplings are validated independently; if any pump or bus cannot be
    found, a ValueError is raised before any coupling is returned.

    Supplier: bus ``mapping.bus_index`` power_available port (power adapter).
    Consumer: water pump labelled ``mapping.pump_label`` water_flow port
    (water adapter).

    Args:
        power: built power adapter.
        water: built water adapter.
        config: experiment configuration.
        pump_mappings: list of pump-to-bus coupling mappings.

    Returns:
        A list of registered-ready :class:`PumpPowerCoupling`, one per
        mapping.

    Raises:
        ValueError: if any bus port or pump asset/port cannot be found.
        ValueError: if duplicate coupling IDs are provided.
    """
    coupling_ids = [m.coupling_id for m in pump_mappings]
    if len(coupling_ids) != len(set(coupling_ids)):
        raise ValueError("Duplicate coupling IDs in pump mappings")

    couplings: list[PumpPowerCoupling] = []
    for mapping in pump_mappings:
        bus_port: Optional[PortId] = power.bus_power_port(mapping.bus_index)
        if bus_port is None:
            raise ValueError(
                f"No power port for bus index {mapping.bus_index}"
            )

        bus_asset = next(
            (
                p.asset_id
                for p in power.last_result().ports
                if p.port_id == bus_port
            ),
            None,
        )
        if bus_asset is None:
            raise ValueError(f"No asset for bus port {bus_port}")

        pump_assets = [
            a
            for a in water.last_result().assets
            if a.asset_type.value == "pump"
            and a.label == mapping.pump_label
        ]
        if len(pump_assets) != 1:
            raise ValueError(
                f"Expected exactly one pump labelled '{mapping.pump_label}', "
                f"found {len(pump_assets)}"
            )
        pump_asset = pump_assets[0].asset_id
        pump_port = PortId.generate(pump_asset, "water_flow")

        rating = PumpRating(
            pump_asset_id=pump_asset,
            rated_hydraulic_kw=mapping.pump_hydraulic_kw,
            design_flow_m3s=mapping.pump_flow_m3s,
            design_head_m=mapping.pump_head_m,
            pump_efficiency=config.pump_efficiency,
            motor_efficiency=config.motor_efficiency,
            power_factor=config.power_factor,
            provenance=Provenance(config.provenance),
        )

        ports = CouplingPortPair(
            supplier_asset_id=bus_asset,
            supplier_port_id=bus_port,
            consumer_asset_id=pump_asset,
            consumer_port_id=pump_port,
        )
        couplings.append(
            PumpPowerCoupling(
                coupling_id=mapping.coupling_id,
                ports=ports,
                rating=rating,
                provenance=Provenance(config.provenance),
            )
        )
    return couplings


# ---------------------------------------------------------------------------
# WNTR .inp path helper
# ---------------------------------------------------------------------------


def _wntr_inp_path(name: str) -> str:
    """Return the runtime path to a bundled WNTR .inp file."""
    return os.path.join(
        os.path.dirname(wntr.__file__), "library", "networks", name
    )


# ---------------------------------------------------------------------------
# Predefined benchmark setups
# ---------------------------------------------------------------------------

# IEEE 30-bus + WNTR Net3 (baseline, already validated)
IEEE_30_NET3_SETUP = BenchmarkSetup(
    power_benchmark=BENCHMARKS["ieee-30-bus"],
    water_benchmark=BENCHMARKS["wntr-net3"],
    build_power=lambda config: build_power_network_generic(
        config, pp.networks.case30, bus_index=10
    ),
    build_water=lambda config: build_water_network_generic(
        config,
        _wntr_inp_path("Net3.inp"),
        forced_pump_closed={"10": "closed"},
    ),
    line_index=12,
    pump_mappings=[
        PumpMapping(
            bus_index=10,
            pump_label="335",
            coupling_id="coupling:pump_335",
            pump_hydraulic_kw=227.1,
            pump_flow_m3s=0.8832627496,
            pump_head_m=26.2128,
        )
    ],
)

# IEEE 14-bus + WNTR Net3 (smaller power network)
# Line 7 removal does NOT island bus 9 (meshed network, alternative path).
IEEE_14_NET3_SETUP = BenchmarkSetup(
    power_benchmark=BENCHMARKS["ieee-14-bus"],
    water_benchmark=BENCHMARKS["wntr-net3"],
    build_power=lambda config: build_power_network_generic(
        config, pp.networks.case14, bus_index=9
    ),
    build_water=lambda config: build_water_network_generic(
        config,
        _wntr_inp_path("Net3.inp"),
        forced_pump_closed={"10": "closed"},
    ),
    line_index=7,
    pump_mappings=[
        PumpMapping(
            bus_index=9,
            pump_label="335",
            coupling_id="coupling:pump_335_ieee14",
            pump_hydraulic_kw=227.1,
            pump_flow_m3s=0.8832627496,
            pump_head_m=26.2128,
        )
    ],
)

# IEEE 118-bus + WNTR Net3 (larger power network)
# Line 103 removal islands bus 72 (validated via contingency analysis).
IEEE_118_NET3_SETUP = BenchmarkSetup(
    power_benchmark=BENCHMARKS["ieee-118-bus"],
    water_benchmark=BENCHMARKS["wntr-net3"],
    build_power=lambda config: build_power_network_generic(
        config, pp.networks.case118, bus_index=72
    ),
    build_water=lambda config: build_water_network_generic(
        config,
        _wntr_inp_path("Net3.inp"),
        forced_pump_closed={"10": "closed"},
    ),
    line_index=103,
    pump_mappings=[
        PumpMapping(
            bus_index=72,
            pump_label="335",
            coupling_id="coupling:pump_335_ieee118",
            pump_hydraulic_kw=227.1,
            pump_flow_m3s=0.8832627496,
            pump_head_m=26.2128,
        )
    ],
)

# IEEE 30-bus + WNTR Net1 (structural validation only)
# Net1 has pumps but none labelled 'nonexistent', so coupling cannot be
# established. This setup verifies the framework reports a missing pump.
IEEE_30_NET1_SETUP = BenchmarkSetup(
    power_benchmark=BENCHMARKS["ieee-30-bus"],
    water_benchmark=BENCHMARKS["wntr-net1"],
    build_power=lambda config: build_power_network_generic(
        config, pp.networks.case30, bus_index=10
    ),
    build_water=lambda config: build_water_network_generic(
        config, _wntr_inp_path("Net1.inp")
    ),
    line_index=12,
    pump_mappings=[
        PumpMapping(
            bus_index=10,
            pump_label="nonexistent",
            coupling_id="coupling:pump_net1",
            pump_hydraulic_kw=227.1,
            pump_flow_m3s=0.8832627496,
            pump_head_m=26.2128,
        )
    ],
)

# IEEE 30-bus + WNTR KY4 (single pump coupling)
# KY4 pump '~@Pump-2' starts open and is coupled to IEEE 30-bus bus 10.
# Line 12 removal islands bus 10 (validated via contingency analysis).
# KY4 pump '~@Pump-1' starts closed and is forced closed to isolate the
# coupling pathway, mirroring the Net3 pump 10 configuration.
IEEE_30_KY4_SETUP = BenchmarkSetup(
    power_benchmark=BENCHMARKS["ieee-30-bus"],
    water_benchmark=BENCHMARKS["wntr-ky4"],
    build_power=lambda config: build_power_network_generic(
        config, pp.networks.case30, bus_index=10
    ),
    build_water=lambda config: build_water_network_generic(
        config,
        _wntr_inp_path("ky4.inp"),
        forced_pump_closed={"~@Pump-1": "closed"},
    ),
    line_index=12,
    pump_mappings=[
        PumpMapping(
            bus_index=10,
            pump_label="~@Pump-2",
            coupling_id="coupling:pump_ky4_2",
            pump_hydraulic_kw=227.1,
            pump_flow_m3s=0.8832627496,
            pump_head_m=26.2128,
        )
    ],
)

# IEEE 118-bus + WNTR KY4 (single pump coupling)
# Line 103 removal islands bus 72 (validated via contingency analysis).
IEEE_118_KY4_SETUP = BenchmarkSetup(
    power_benchmark=BENCHMARKS["ieee-118-bus"],
    water_benchmark=BENCHMARKS["wntr-ky4"],
    build_power=lambda config: build_power_network_generic(
        config, pp.networks.case118, bus_index=72
    ),
    build_water=lambda config: build_water_network_generic(
        config,
        _wntr_inp_path("ky4.inp"),
        forced_pump_closed={"~@Pump-1": "closed"},
    ),
    line_index=103,
    pump_mappings=[
        PumpMapping(
            bus_index=72,
            pump_label="~@Pump-2",
            coupling_id="coupling:pump_ky4_2_ieee118",
            pump_hydraulic_kw=227.1,
            pump_flow_m3s=0.8832627496,
            pump_head_m=26.2128,
        )
    ],
)

# IEEE 30-bus + WNTR KY4 (multi-pump coupling)
# Two pumps coupled to different buses:
#   Pump '~@Pump-2' -> bus 10 (line 12 removal islands bus 10 -> pump off)
#   Pump '~@Pump-1' -> bus 12 (not affected by line 12 outage -> stays on)
# KY4 pump '~@Pump-1' starts closed; forced open to enable coupling.
# Line 12 removal islands bus 10 (validated via contingency analysis).
# This tests multi-pump coupling with partial outage (one pump affected,
# one pump unaffected).
IEEE_30_KY4_MULTI_SETUP = BenchmarkSetup(
    power_benchmark=BENCHMARKS["ieee-30-bus"],
    water_benchmark=BENCHMARKS["wntr-ky4"],
    build_power=lambda config: build_power_network_generic(
        config, pp.networks.case30, bus_index=10
    ),
    build_water=lambda config: build_water_network_generic(
        config,
        _wntr_inp_path("ky4.inp"),
        forced_pump_closed={"~@Pump-1": "open"},
    ),
    line_index=12,
    pump_mappings=[
        PumpMapping(
            bus_index=10,
            pump_label="~@Pump-2",
            coupling_id="coupling:pump_ky4_2_multi",
            pump_hydraulic_kw=227.1,
            pump_flow_m3s=0.8832627496,
            pump_head_m=26.2128,
        ),
        PumpMapping(
            bus_index=12,
            pump_label="~@Pump-1",
            coupling_id="coupling:pump_ky4_1_multi",
            pump_hydraulic_kw=227.1,
            pump_flow_m3s=0.8832627496,
            pump_head_m=26.2128,
        ),
    ],
)

# All predefined setups, keyed by setup id
BENCHMARK_SETUPS: dict[str, BenchmarkSetup] = {
    "ieee30-net3": IEEE_30_NET3_SETUP,
    "ieee14-net3": IEEE_14_NET3_SETUP,
    "ieee118-net3": IEEE_118_NET3_SETUP,
    "ieee30-net1": IEEE_30_NET1_SETUP,
    "ieee30-ky4": IEEE_30_KY4_SETUP,
    "ieee118-ky4": IEEE_118_KY4_SETUP,
    "ieee30-ky4-multi": IEEE_30_KY4_MULTI_SETUP,
}


def get_benchmark_setup(setup_id: str) -> BenchmarkSetup:
    """Return the benchmark setup for ``setup_id``.

    Raises:
        KeyError: if the setup id is not registered.
    """
    if setup_id not in BENCHMARK_SETUPS:
        raise KeyError(
            f"Unknown benchmark setup '{setup_id}'. Registered: "
            f"{sorted(BENCHMARK_SETUPS)}"
        )
    return BENCHMARK_SETUPS[setup_id]


def list_benchmark_setups() -> list[str]:
    """Return all registered benchmark setup ids."""
    return sorted(BENCHMARK_SETUPS)
