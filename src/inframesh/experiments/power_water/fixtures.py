"""Fixtures for the power->water cascade experiment.

Builds the pandapower IEEE 30-bus network with the pump 335 load, the WNTR
Net3 network with pump 10 forced out of service, and the typed pump coupling
between bus 10's power port and pump 335's water port.

No synthetic service calculations are introduced: all topology, ratings and
parameters come from the benchmark fixtures or from explicitly documented
assumptions recorded in :mod:`experiments.power_water.config`.
"""

from __future__ import annotations

import os
from typing import Optional

import pandapower as pp
import wntr

from inframesh.adapters.power import PowerAdapter
from inframesh.adapters.water import WaterAdapter, WaterAdapterConfig
from inframesh.coupling import CouplingPortPair, PumpPowerCoupling, PumpRating
from inframesh.domain.ids import PortId
from inframesh.domain.provenance import Provenance

from .config import ExperimentConfig


def build_power_network(
    config: ExperimentConfig,
) -> tuple[pp.pandapowerNet, PowerAdapter]:
    """Build the IEEE 30-bus network with the pump 335 load.

    The pump load is attached to radial leaf bus index 10 (name ``11``,
    135 kV). Line index 12 is its only supply path; removing it islands
    that bus. The load represents the rated electrical demand of pump 335.

    Args:
        config: experiment configuration.

    Returns:
        The pandapower network and a built, validated power adapter.
    """
    net = pp.networks.case30()
    pp.create_load(
        net,
        bus=config.bus_index,
        p_mw=config.pump_load_kw / 1000.0,
        q_mvar=config.pump_load_kvar / 1000.0,
        name="pump_335",
    )

    adapter = PowerAdapter()
    adapter.build(net)
    adapter.validate()
    return net, adapter


def build_water_network(
    config: ExperimentConfig,
) -> WaterAdapter:
    """Build the WNTR Net3 network for the experiment.

    Pump 10 (Lake source) is forced closed and all pump time controls are
    removed so the coordinator owns pump operating conditions and the only
    powered pathway is pump 335. The network is loaded from the bundled
    Net3.inp at runtime and is never copied into the repository.

    Args:
        config: experiment configuration.

    Returns:
        A built, validated water adapter backed by a deep-copied template.
    """
    inp = os.path.join(
        os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp"
    )
    wn = wntr.network.WaterNetworkModel(inp)

    forced: dict[str, str] = {}
    if config.forced_pump10_closed:
        forced["10"] = "closed"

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
            forced_link_status=forced,
        )
    )
    adapter.build(wn)
    adapter.validate()
    return adapter


def build_coupling(
    power: PowerAdapter,
    water: WaterAdapter,
    config: ExperimentConfig,
) -> PumpPowerCoupling:
    """Build the typed electricity->water pump coupling.

    Supplier: bus ``config.bus_index`` power_available port (power adapter).
    Consumer: Net3 pump 335 water_flow port (water adapter).

    Args:
        power: built power adapter.
        water: built water adapter.
        config: experiment configuration.

    Returns:
        A registered-ready :class:`coupling.PumpPowerCoupling`.

    Raises:
        ValueError: if the bus port or pump 335 asset/port cannot be found.
    """
    bus_port: Optional[PortId] = power.bus_power_port(config.bus_index)
    if bus_port is None:
        raise ValueError(
            f"No power port for bus index {config.bus_index}"
        )

    bus_asset = next(
        (p.asset_id for p in power.last_result().ports if p.port_id == bus_port),
        None,
    )
    if bus_asset is None:
        raise ValueError(f"No asset for bus port {bus_port}")

    pump_assets = [
        a
        for a in water.last_result().assets
        if a.asset_type.value == "pump" and a.label == "335"
    ]
    if len(pump_assets) != 1:
        raise ValueError(
            f"Expected exactly one pump labelled '335', found {len(pump_assets)}"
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
        coupling_id="coupling:pump_335",
        ports=ports,
        rating=rating,
        provenance=Provenance(config.provenance),
    )
