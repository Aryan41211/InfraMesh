"""P0 feasibility experiment: WNTR/EPANET hydraulic simulation on a built-in test network.

Uses WNTR's built-in example network (Net3). No external dataset download required.
"""
import wntr
import wntr.network.controls as controls

# Use WNTR's built-in Net3 example INP file (shipped in wntr/library/networks)
import os
inp_file = os.path.join(os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp")
wn = wntr.network.WaterNetworkModel(inp_file)
print("WNTR Net3 water network:")
print("  junctions:", len(list(wn.junctions())))
print("  pipes:", len(list(wn.pipes())))
print("  tanks:", len(list(wn.tanks())))
print("  pumps:", len(list(wn.pumps())))
print("  reservoirs:", len(list(wn.reservoirs())))

# Run extended-period hydraulic simulation
sim = wntr.sim.WNTRSimulator(wn)
results = sim.run_sim()
print("  hydraulic simulation completed:")
print("  pressure result shape:", results.node["pressure"].shape)
print("  flow result shape:", results.link["flowrate"].shape)
print("  time steps:", results.node["pressure"].index.size)
print("  min pressure:", float(results.node["pressure"].min().min()), "psi")
print("  max pressure:", float(results.node["pressure"].max().max()), "psi")
print("WNTR/EPANET EXPERIMENT: PASS")
