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
class BenchmarkSetup:
    """Complete specification for one benchmark experiment configuration.

    Attributes:
        power_benchmark: provenance record for the power network.
        water_benchmark: provenance record for the water network.
        build_power: callable(config) -> (pandapowerNet, PowerAdapter).
        build_water: callable(config) -> WaterAdapter.
        bus_index: pandapower bus index carrying the pump load.
        line_index: pandapower line index whose removal islands the pump bus.
        pump_label: label of the water pump asset to couple.
        pump_hydraulic_kw: rated hydraulic power of the coupled pump (kW).
        pump_flow_m3s: design flow of the coupled pump (m^3/s).
        pump_head_m: design head gain of the coupled pump (m).
        coupling_id: stable identifier for the coupling.
    """

    power_benchmark: BenchmarkProvenance
    water_benchmark: BenchmarkProvenance
    build_power: Callable[[ExperimentConfig], tuple[pp.pandapowerNet, PowerAdapter]]
    build_water: Callable[[ExperimentConfig], WaterAdapter]
    bus_index: int
    line_index: int
    pump_label: str
    pump_hydraulic_kw: float
    pump_flow_m3s: float
    pump_head_m: float
    coupling_id: str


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
            demand_model="PDD",
            minimum_pressure_m=0.0,
            required_pressure_m=20.0,
            pressure_exponent=0.5,
            remove_controls=config.remove_water_controls,
            forced_link_status=forced_pump_closed or {},
        )
    )
    adapter.build(wn)
    adapter.validate()
    return adapter


def build_coupling_generic(
    power: PowerAdapter,
    water: WaterAdapter,
    config: ExperimentConfig,
    bus_index: int,
    pump_label: str,
    coupling_id: str,
) -> PumpPowerCoupling:
    """Build a typed electricity->water pump coupling for any benchmark.

    Supplier: bus ``bus_index`` power_available port (power adapter).
    Consumer: water pump labelled ``pump_label`` water_flow port
    (water adapter).

    Args:
        power: built power adapter.
        water: built water adapter.
        config: experiment configuration.
        bus_index: pandapower bus index carrying the pump load.
        pump_label: label of the water pump asset to couple.
        coupling_id: stable identifier for the coupling.

    Returns:
        A registered-ready :class:`PumpPowerCoupling`.

    Raises:
        ValueError: if the bus port or pump asset/port cannot be found.
    """
    bus_port: Optional[PortId] = power.bus_power_port(bus_index)
    if bus_port is None:
        raise ValueError(f"No power port for bus index {bus_index}")

    bus_asset = next(
        (p.asset_id for p in power.last_result().ports if p.port_id == bus_port),
        None,
    )
    if bus_asset is None:
        raise ValueError(f"No asset for bus port {bus_port}")

    pump_assets = [
        a
        for a in water.last_result().assets
        if a.asset_type.value == "pump" and a.label == pump_label
    ]
    if len(pump_assets) != 1:
        raise ValueError(
            f"Expected exactly one pump labelled '{pump_label}', "
            f"found {len(pump_assets)}"
        )
    pump_asset = pump_assets[0].asset_id
    pump_port = PortId.generate(pump_asset, "water_flow")

    rating = PumpRating(
        pump_asset_id=pump_asset,
        rated_hydraulic_kw=config.pump_hydraulic_kw,
        design_flow_m3s=config.pump_flow_m3s,
        design_head_m=config.pump_head_m,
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
    return PumpPowerCoupling(
        coupling_id=coupling_id,
        ports=ports,
        rating=rating,
        provenance=Provenance(config.provenance),
    )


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
    bus_index=10,
    line_index=12,
    pump_label="335",
    pump_hydraulic_kw=227.1,
    pump_flow_m3s=0.8832627496,
    pump_head_m=26.2128,
    coupling_id="coupling:pump_335",
)

# IEEE 14-bus + WNTR Net3 (new benchmark: smaller power network)
# Line 7 removal islands bus 9 (validated via contingency analysis).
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
    bus_index=9,
    line_index=7,
    pump_label="335",
    pump_hydraulic_kw=227.1,
    pump_flow_m3s=0.8832627496,
    pump_head_m=26.2128,
    coupling_id="coupling:pump_335_ieee14",
)

# IEEE 118-bus + WNTR Net3 (new benchmark: larger power network)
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
    bus_index=72,
    line_index=103,
    pump_label="335",
    pump_hydraulic_kw=227.1,
    pump_flow_m3s=0.8832627496,
    pump_head_m=26.2128,
    coupling_id="coupling:pump_335_ieee118",
)

# IEEE 30-bus + WNTR Net1 (structural validation only)
# Net1 has no pumps, so coupling cannot be established. This setup is used
# to verify that the framework correctly reports a missing pump asset.
IEEE_30_NET1_SETUP = BenchmarkSetup(
    power_benchmark=BENCHMARKS["ieee-30-bus"],
    water_benchmark=BENCHMARKS["wntr-net1"],
    build_power=lambda config: build_power_network_generic(
        config, pp.networks.case30, bus_index=10
    ),
    build_water=lambda config: build_water_network_generic(
        config, _wntr_inp_path("Net1.inp")
    ),
    bus_index=10,
    line_index=12,
    pump_label="nonexistent",
    pump_hydraulic_kw=227.1,
    pump_flow_m3s=0.8832627496,
    pump_head_m=26.2128,
    coupling_id="coupling:pump_net1",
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
    bus_index=10,
    line_index=12,
    pump_label="~@Pump-2",
    pump_hydraulic_kw=227.1,
    pump_flow_m3s=0.8832627496,
    pump_head_m=26.2128,
    coupling_id="coupling:pump_ky4_2",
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
    bus_index=72,
    line_index=103,
    pump_label="~@Pump-2",
    pump_hydraulic_kw=227.1,
    pump_flow_m3s=0.8832627496,
    pump_head_m=26.2128,
    coupling_id="coupling:pump_ky4_2_ieee118",
)

# All predefined setups, keyed by setup id
BENCHMARK_SETUPS: dict[str, BenchmarkSetup] = {
    "ieee30-net3": IEEE_30_NET3_SETUP,
    "ieee14-net3": IEEE_14_NET3_SETUP,
    "ieee118-net3": IEEE_118_NET3_SETUP,
    "ieee30-net1": IEEE_30_NET1_SETUP,
    "ieee30-ky4": IEEE_30_KY4_SETUP,
    "ieee118-ky4": IEEE_118_KY4_SETUP,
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
