r"""Independent WNTR Net3 hydraulic comparison harness against EPANET (WP-4).

This module prepares a comparison between InfraMesh's WNTR-based Net3
hydraulic simulation results and an independent EPANET reference.

STATUS: BLOCKED - EPANET is not available in this environment.

No EPANET executable was found on the system PATH or in standard
installation directories (C:\Program Files\EPANET,
C:\Program Files (x86)\EPANET).

Until EPANET (or an equivalent independent hydraulic solver) is made
available, no independent numerical comparison can be performed. This
harness documents the inputs, outputs, and comparison procedure so the
comparison can be executed when the reference solver becomes available.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ComparisonBlocker:
    """Records why an independent comparison cannot be executed."""

    reference_solver: str
    available: bool
    reason: str
    required_action: str


@dataclass
class InputEquivalenceItem:
    """One item in the input-equivalence table."""

    parameter: str
    wntr_value: Any
    epanet_value: Any
    equivalent: bool
    notes: str = ""


@dataclass
class OutputComparisonItem:
    """One item in the output comparison."""

    quantity: str
    wntr_value: Any
    epanet_value: Any
    abs_error: Any
    rel_error: Any
    tolerance: Any
    pass_fail: str = "NOT COMPARED"


BLOCKER = ComparisonBlocker(
    reference_solver="EPANET",
    available=False,
    reason=(
        "No EPANET executable found on system PATH or in standard "
        + r"installation directories (C:\Program Files\EPANET, "
        r"C:\Program Files (x86)\EPANET)"
        + ". WNTR 1.5.0 is available and uses the EPANET-compatible "
        "hydraulic solver internally, but this is not an independent "
        "EPANET execution. The epanettools Python package (1.0.0) was "
        "also attempted for installation but failed to build from "
        "source (no pre-built wheel available for this platform)."
    ),
    required_action=(
        "Install EPANET (https://www.epa.gov/water-research/epanet) "
        "and make the epanet2 or epanet command-line executable "
        "available on the system PATH. Alternatively, make Net3.inp "
        "reference results from an independent EPANET execution "
        "available for comparison."
    ),
)

# ---------------------------------------------------------------------------
# Input equivalence table template
# ---------------------------------------------------------------------------
# When EPANET becomes available, populate this table by comparing the
# WNTR Net3 model against the EPANET Net3.inp input file.
#
# Parameters to verify:
#   - Network topology (junctions, pipes, pumps, tanks, reservoirs)
#   - Node elevations
#   - Pipe lengths, diameters, roughness
#   - Minor losses
#   - Pump curves
#   - Pump controls and status
#   - Reservoir heads
#   - Tank dimensions and initial levels
#   - Demand values and demand patterns
#   - Pressure-dependent demand settings (required pressure, minimum
#     pressure, pressure exponent)
#   - Hydraulic timestep
#   - Simulation duration
#   - Report timestep
#   - Unit conventions (SI vs US customary)
#
# Document any model transformations introduced by WNTR when reading
# the Net3.inp file.

INPUT_EQUIVALENCE_ITEMS: list[InputEquivalenceItem] = []

# ---------------------------------------------------------------------------
# Output comparison template
# ---------------------------------------------------------------------------
# When EPANET becomes available, compare at matching simulation times:
#
# Junction results:
#   - Pressure (m or psi)
#   - Hydraulic head (m or ft)
#   - Demand (LPS or GPM)
#   - Delivered demand
#
# Pipe results:
#   - Flow (LPS or GPM)
#   - Velocity (m/s or ft/s)
#   - Head loss (m/1000m or ft/1000ft)
#   - Status (open/closed)
#
# Tank results:
#   - Water level (m or ft)
#   - Volume
#   - Inflow/outflow
#
# Pump results:
#   - Pump state (on/off)
#   - Flow and head
#
# System-level:
#   - Hydraulic balance
#   - Solver convergence

OUTPUT_COMPARISON_ITEMS: list[OutputComparisonItem] = []

# ---------------------------------------------------------------------------
# Net3 node 10 negative-pressure investigation
# ---------------------------------------------------------------------------
# Previous work identified negative pressure at node 10:
#   - Node elevation: 44.81 m
#   - Minimum required head for non-negative pressure: 64.81 m
#   - Lake reservoir head: 50.90 m
#   - Negative pressure reportedly persists regardless of Pump 10 state
#
# When EPANET becomes available:
#   1. Recheck these values against the actual Net3 model
#   2. Determine whether EPANET reproduces negative pressure at node 10
#   3. Distinguish:
#      a. A property of the benchmark fixture
#      b. A solver-specific numerical result
#      c. Evidence about physical infrastructure

NEGATIVE_PRESSURE_NODE_10 = {
    "elevation_m": 44.81,
    "min_required_head_m": 64.81,
    "lake_reservoir_head_m": 50.90,
    "reproduced_by_epanet": None,  # To be filled when EPANET is available
    "epanet_negative_pressure_cells": None,
    "wntr_negative_pressure_cells": None,
}


# ---------------------------------------------------------------------------
# Reproduction commands (to be executed when EPANET is available)
# ---------------------------------------------------------------------------
REPRODUCTION_COMMANDS = """
# 1. Run WNTR Net3 hydraulic simulation (InfraMesh):
#    set PYTHONPATH=src
#    python -c "
#    import wntr
#    import os
#    inp = os.path.join(os.path.dirname(wntr.__file__), 'library', 'networks', 'Net3.inp')
#    wn = wntr.network.WaterNetworkModel(inp)
#    sim = wntr.sim.WNTRSimulator(wn)
#    results = sim.run_sim()
#    print(results.node['pressure'].to_string())
#    print(results.link['flowrate'].to_string())
#    "
#
# 2. Run EPANET on Net3.inp:
#    epanet2 Net3.inp Net3.rpt
#    # Parse Net3.rpt for pressures, flows, tank levels
#
# 3. Compare outputs at matching simulation times using the equivalence
#    table and error metrics above.
"""


def record_blocker() -> dict[str, Any]:
    """Return the blocker record as a dictionary."""
    return {
        "reference_solver": BLOCKER.reference_solver,
        "available": BLOCKER.available,
        "reason": BLOCKER.reason,
        "required_action": BLOCKER.required_action,
        "status": "NOT COMPLETED",
    }


if __name__ == "__main__":
    print("WP-4: Independent WNTR Net3 comparison against EPANET")
    print(f"  Reference solver: {BLOCKER.reference_solver}")
    print(f"  Available: {BLOCKER.available}")
    print(f"  Reason: {BLOCKER.reason}")
    print(f"  Status: NOT COMPLETED")
    print()
    print("Required action:", BLOCKER.required_action)
    print()
    print("Input equivalence items documented:", len(INPUT_EQUIVALENCE_ITEMS))
    print("Output comparison items documented:", len(OUTPUT_COMPARISON_ITEMS))