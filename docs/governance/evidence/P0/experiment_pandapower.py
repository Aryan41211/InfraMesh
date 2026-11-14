"""P0 feasibility experiment: pandapower power flow on a built-in benchmark network.

Uses only pandapower's built-in small benchmark fixture (mv_oberrhein).
No external dataset download required. Results recorded below.
"""
import pandapower as pp
import pandapower.networks as pn

net = pn.mv_oberrhein()
print("pandapower mv_oberrhein network:")
print("  buses:", len(net.bus))
print("  lines:", len(net.line))
print("  transformers:", len(net.trafo))
print("  loads:", len(net.load))

pp.runpp(net)
print("  power flow converged:", bool(net.converged))
print("  max bus voltage pu:", float(net.res_bus.vm_pu.max()))
print("  min bus voltage pu:", float(net.res_bus.vm_pu.min()))
print("  res_bus columns:", list(net.res_bus.columns))
print("PANDAPOWER EXPERIMENT: PASS")
