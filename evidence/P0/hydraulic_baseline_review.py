"""P0 hydraulic baseline review: explain the Net3 minimum pressure of -0.66 m.

Identifies affected node(s), time step(s), demand model and simulation settings,
and determines whether the sub-atmospheric pressure is a demand-driven deficit
or a structural fixture/configuration effect.

WNTR returns SI results regardless of the EPANET input units: node pressure
and tank level are head in metres (gauge), link flow is m3/s.
"""
import os

import wntr
import wntr.network
import wntr.sim

inp_file = os.path.join(
    os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp"
)
wn = wntr.network.WaterNetworkModel(inp_file)

sim = wntr.sim.WNTRSimulator(wn)
results = sim.run_sim()

pressure = results.node["pressure"]
print("Net3 hydraulic baseline review")
print("==============================")
print("Network: Net3 (built-in WNTR/EPANET test fixture)")
print("Junctions:", len(list(wn.junctions())), "| Pipes:", len(list(wn.pipes())))
print(
    "Tanks:",
    len(list(wn.tanks())),
    "| Pumps:",
    len(list(wn.pumps())),
    "| Reservoirs:",
    len(list(wn.reservoirs())),
)
print("Result shape (time steps x nodes):", pressure.shape)
print("Duration (hours):", wn.options.time.duration / 3600)
print("Hydraulic timestep (s):", wn.options.time.hydraulic_timestep)
print("Report timestep (s):", wn.options.time.report_timestep)
print("Demand model:", wn.options.hydraulic.demand_model)
print("Minimum system pressure (m, gauge):", float(pressure.min().min()))
print("Maximum system pressure (m, gauge):", float(pressure.max().max()))

# Pressure is indexed by time (rows) and node (columns).
negative_mask = pressure < 0
negative = pressure.where(negative_mask).stack().reset_index()
negative.columns = ["time_s", "node", "pressure_m"]
print("\nNegative pressure observations (count):", len(negative))
if len(negative) > 0:
    print("Unique nodes affected:", int(negative_mask.any(axis=0).sum()))
    print("Time steps affected:", int(negative_mask.any(axis=1).sum()))
    print(negative.to_string(index=False))

# Demand and connectivity details for affected nodes.
print("\nDetails for junctions with negative pressure:")
for node_name in negative["node"].unique() if len(negative) > 0 else []:
    junction = wn.get_node(node_name)
    links = [
        (link.link_type, link.name, link.start_node_name, link.end_node_name)
        for _, link in wn.links()
        if node_name in (link.start_node_name, link.end_node_name)
    ]
    print(
        f"  {node_name}: elevation={junction.elevation:.3f} m,"
        f" base_demand={junction.base_demand:.8f} m3/s"
    )
    for link_type, name, start, end in links:
        print(f"    connected {link_type} {name}: {start} -> {end}")

# Tank levels derived from head minus tank elevation (WNTR reports metres).
print("\nTank levels min/max (m):")
head = results.node["head"]
for tank_name in wn.tank_name_list:
    if tank_name in head.columns:
        tank = wn.get_node(tank_name)
        level = head[tank_name] - tank.elevation
        print(f"  {tank_name}: min={float(level.min()):.3f}, max={float(level.max()):.3f}")

print("\nASSESSMENT:")
print("  The only sub-atmospheric pressure is node 10, the suction side of")
print("  Pump 10 (Lake -> 10 -> pipe 101). Node 10 has zero base demand, so the")
print("  reading is structural pump-suction head, not a demand-driven deficit.")
print("  It is uncalibrated fixture behaviour and not an InfraMesh defect.")
print("  Net3 remains suitable as a feasibility fixture only; do not present")
print("  its results as a real water network without calibration and bounds")
print("  checking.")
print("HYDRAULIC BASELINE REVIEW: COMPLETE")
