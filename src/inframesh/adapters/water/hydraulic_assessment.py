"""Hydraulic validation and assessment results for water networks.

Provides a structured, numerically-grounded assessment of a WNTR/EPANET
extended-period simulation:

* Pressure-deficit analysis: per-junction pressure vs a required pressure
  (default 20 m gauge head), with total and maximum deficit quantities.
* Negative-pressure scope: cell count, affected nodes and timesteps
  (replicating the audited Net3 baseline: 8 observations on node 10).
* Tank level validation: tank level derived as ``head - elevation`` (WNTR
  reports head, not tank level directly).
* Pump operating conditions: flow range across the simulation horizon.
* Pipe capacity constraints: maximum velocity and pipes above a velocity
  limit (default 3 m/s).

All pressures are gauge head in metres; flows are in m3/s; velocities in
m/s. WNTR returns SI results regardless of the GPM units in the EPANET
input file.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


def _get(mapping: object, key: str) -> object:
    """Read a key from a results mapping that supports item access.

    WNTR ``results.node`` / ``results.link`` are ``OrderedDict`` instances
    (item access via ``[]``), not attribute containers. Fall back to
    ``getattr`` for any other mapping-like object.
    """
    if mapping is None:
        return None
    try:
        return mapping[key]
    except (KeyError, TypeError):
        return getattr(mapping, key, None)


@dataclass
class HydraulicAssessment:
    """Structured assessment of a solved WNTR water network.

    Attributes:
        required_pressure_m: required pressure (gauge head) in metres used
            for the deficit analysis.
        max_velocity_mps: velocity limit in m/s used to flag pipes.
        simulation_timesteps: number of hydraulic timesteps assessed.
        nodes_assessed: number of junctions assessed for pressure.
        min_pressure_m / max_pressure_m: extreme junction pressures in m.
        min_pressure_node / max_pressure_node: node at each extreme.
        negative_pressure_cells: number of junction-time cells below 0 m.
        negative_pressure_nodes: unique junctions with any negative pressure.
        negative_pressure_timesteps: timesteps with any negative pressure.
        junctions_below_required: junctions below required pressure at any
            timestep.
        total_pressure_deficit_m: sum over all junction-time cells of
            max(0, required - pressure), in metre-cells.
        max_pressure_deficit_m: largest single-cell pressure deficit in m.
        max_pressure_deficit_node: node carrying the largest deficit.
        tank_levels: mapping tank node -> (min_level_m, max_level_m),
            derived as head - elevation.
        pump_operating: mapping pump name -> {"min_flow_m3s", "max_flow_m3s"}.
        pipe_velocity_max_mps: maximum pipe velocity in m/s.
        pipe_velocity_max_pipe: pipe carrying the maximum velocity.
        pipes_above_velocity_limit: pipe names above max_velocity_mps.
    """

    required_pressure_m: float = 20.0
    max_velocity_mps: float = 3.0
    simulation_timesteps: int = 0
    nodes_assessed: int = 0

    min_pressure_m: Optional[float] = None
    max_pressure_m: Optional[float] = None
    min_pressure_node: Optional[str] = None
    max_pressure_node: Optional[str] = None

    negative_pressure_cells: int = 0
    negative_pressure_nodes: list[str] = field(default_factory=list)
    negative_pressure_timesteps: list[float] = field(default_factory=list)

    junctions_below_required: list[str] = field(default_factory=list)
    total_pressure_deficit_m: float = 0.0
    max_pressure_deficit_m: float = 0.0
    max_pressure_deficit_node: Optional[str] = None
    max_pressure_deficit_timestep: Optional[float] = None

    tank_levels: dict[str, tuple[float, float]] = field(default_factory=dict)
    pump_operating: dict[str, dict[str, float]] = field(default_factory=dict)

    pipe_velocity_max_mps: Optional[float] = None
    pipe_velocity_max_pipe: Optional[str] = None
    pipes_above_velocity_limit: list[str] = field(default_factory=list)

    # ------------------------------------------------------------------
    # Derived compliance flags
    # ------------------------------------------------------------------
    @property
    def has_negative_pressure(self) -> bool:
        return self.negative_pressure_cells > 0

    @property
    def pressure_meets_required(self) -> bool:
        return len(self.junctions_below_required) == 0

    @property
    def velocities_within_limit(self) -> bool:
        return len(self.pipes_above_velocity_limit) == 0


def assess_hydraulics(
    wn: object,
    results: object,
    required_pressure_m: float = 20.0,
    max_velocity_mps: float = 3.0,
) -> HydraulicAssessment:
    """Assess a solved WNTR water network.

    Args:
        wn: A WNTR ``WaterNetworkModel``.
        results: Results from ``WNTRSimulator(wn).run_sim()``.
        required_pressure_m: required pressure (gauge head) in metres.
        max_velocity_mps: pipe velocity limit in m/s.

    Returns:
        A :class:`HydraulicAssessment` with pressure-deficit, tank-level,
        pump-operating and pipe-velocity findings.
    """
    assessment = HydraulicAssessment(
        required_pressure_m=required_pressure_m,
        max_velocity_mps=max_velocity_mps,
    )

    pressure = _get(results.node, "pressure")
    head = _get(results.node, "head")
    velocity = _get(results.link, "velocity")
    flowrate = _get(results.link, "flowrate")

    # Junctions are the pressure-assessed (demand) nodes.
    junction_names = list(getattr(wn, "junction_name_list", []) or [])
    assessment.nodes_assessed = len(junction_names)

    if pressure is not None and len(junction_names) > 0:
        # Restrict to junction columns; tanks/reservoirs have fixed head.
        present_junctions = [n for n in junction_names if n in pressure.columns]
        pj = pressure[present_junctions] if present_junctions else pressure

        assessment.simulation_timesteps = int(len(pj))

        # Pressure extremes.
        assessment.min_pressure_m = float(pj.min().min())
        assessment.max_pressure_m = float(pj.max().max())
        if len(pj) > 0:
            min_col = pj.min().idxmin()
            max_col = pj.max().idxmax()
            assessment.min_pressure_node = str(min_col)
            assessment.max_pressure_node = str(max_col)

        # Negative pressure scope (mirrors the audited Net3 baseline).
        negative_mask = pj < 0
        assessment.negative_pressure_cells = int(negative_mask.sum().sum())
        assessment.negative_pressure_nodes = sorted(
            str(n) for n in negative_mask.any(axis=0).index[negative_mask.any(axis=0)]
        )
        assessment.negative_pressure_timesteps = sorted(
            float(t)
            for t in negative_mask.any(axis=1).index[negative_mask.any(axis=1)]
        )

        # Pressure-deficit analysis vs required pressure.
        deficit = (required_pressure_m - pj).clip(lower=0.0)
        below_required_mask = deficit > 0
        assessment.junctions_below_required = sorted(
            str(n)
            for n in below_required_mask.any(axis=0).index[
                below_required_mask.any(axis=0)
            ]
        )
        assessment.total_pressure_deficit_m = float(deficit.sum().sum())
        if len(deficit) > 0 and deficit.values.any():
            cell = deficit.values.argmax()
            row_idx = cell // deficit.shape[1]
            col_idx = cell % deficit.shape[1]
            assessment.max_pressure_deficit_m = float(deficit.values.flat[cell])
            assessment.max_pressure_deficit_node = str(
                deficit.columns[col_idx]
            )
            assessment.max_pressure_deficit_timestep = float(
                deficit.index[row_idx]
            )

    # --- Tank levels derived from head - elevation ---------------------
    if head is not None:
        tank_names = list(getattr(wn, "tank_name_list", []) or [])
        for tank_name in tank_names:
            if tank_name in head.columns:
                tank = wn.get_node(tank_name)
                elevation = float(getattr(tank, "elevation", 0.0))
                level = head[tank_name] - elevation
                assessment.tank_levels[tank_name] = (
                    float(level.min()),
                    float(level.max()),
                )

    # --- Pump operating conditions -------------------------------------
    pump_names = list(getattr(wn, "pump_name_list", []) or [])
    if flowrate is not None:
        for pump_name in pump_names:
            if pump_name in flowrate.columns:
                series = flowrate[pump_name]
                assessment.pump_operating[pump_name] = {
                    "min_flow_m3s": float(series.min()),
                    "max_flow_m3s": float(series.max()),
                }

    # --- Pipe velocity constraints -------------------------------------
    pipe_names = list(getattr(wn, "pipe_name_list", []) or [])
    if velocity is not None and len(pipe_names) > 0:
        present_pipes = [n for n in pipe_names if n in velocity.columns]
        vj = velocity[present_pipes] if present_pipes else velocity
        assessment.pipe_velocity_max_mps = float(vj.max().max())
        if len(vj) > 0:
            assessment.pipe_velocity_max_pipe = str(
                vj.max().idxmax()
            )
        over_limit = vj.columns[(vj > max_velocity_mps).any(axis=0)]
        assessment.pipes_above_velocity_limit = sorted(str(n) for n in over_limit)

    return assessment
