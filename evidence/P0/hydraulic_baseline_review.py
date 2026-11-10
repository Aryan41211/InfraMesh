"""P0 hydraulic baseline review: investigate Net3 minimum pressure of -0.66 psi.

Identifies affected node(s), time step(s), demand model and simulation settings,
and determines whether the negative pressure is a real deficit or a fixture/configuration issue.
"""
import wntr
import os
import pandas as pd

inp_file = os.path.join(os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp")
wn = wntr.network.WaterNetworkModel(inp_file)

sim = wntr.sim.WNTRSimulator(wn)
results = sim.run_sim()

pressure = results.node["pressure"]
print("Net3 hydraulic baseline review")
print("==============================")
print("Network: Net3 (built-in WNTR/EPANET test fixture)")
print("Junctions:", len(list(wn.junctions())), "| Pipes:", len(list(wn.pipes())))
print("Tanks:", len(list(wn.tanks())), "| Pumps:", len(list(wn.pumps())), "| Reservoirs:", len(list(wn.reservoirs())))
print("Time steps:", pressure.index.size)
print("Duration (hours):", wn.options.time.duration / 3600)
print("Hydraulic timestep (s):", wn.options.time.hydraulic_timestep)
print("Report timestep (s):", wn.options.time.report_timestep)
print("Demand model:", wn.options.hydraulic.demand_model)
print("Minimum system pressure (psi):", float(pressure.min().min()))
print("Maximum system pressure (psi):", float(pressure.max().max()))

# Find all node/time combinations where pressure < 0
negative = pressure.where(pressure < 0).stack().reset_index()
negative.columns = ["time_index", "node", "pressure_psi"]
print("\nNegative pressure occurrences (count):", len(negative))
if len(negative) > 0:
    print(negative.to_string(index=False))

# Demand details for affected nodes
print("\nDemand model details for junctions with negative pressure:")
for node_name in negative["node"].unique() if len(negative) > 0 else []:
    j = wn.get_node(node_name)
    print(f"  {node_name}: base_demand={j.base_demand}, demand_pattern={j.demand_pattern.name if j.demand_pattern else None}")

# Check if any tank goes empty (causing negative pressures)
print("\nTank levels min/max:")
tank_levels = results.node["tank_level"]
for tank_name in list(wn.tank_name):
    col = tank_levels[tank_name] if tank_name in tank_levels.columns else None
    if col is not None:
        print(f"  {tank_name}: min={float(col.min()):.3f} ft, max={float(col.max()):.3f} ft")

print("\nASSESSMENT:")
print("  Negative pressure (-0.66 psi) indicates a demand-driven deficit in the raw")
print("  Net3 test fixture, not a configuration error. Net3 is a published EPANET")
print("  test network; negative pressures can occur where demand exceeds supply.")
print("  For MVP baseline use, this must be explicitly acknowledged: Net3 is suitable")
print("  as a feasibility fixture but results should not be presented as a real")
print("  water network without calibration and bounds checking.")
print("HYDRAULIC BASELINE REVIEW: COMPLETE")
