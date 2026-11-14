"""Electricity-to-water cascade experiment package.

Runs a reproducible power->pump->water cascade scenario with the real
coordinator, pandapower (IEEE 30-bus) and WNTR (Net3) solvers, comparing
an isolated run against a coupled run, and reporting resilience metrics.

Design rules:
* No synthetic service calculations: service is produced by the solvers.
* Coupling is explicit, typed and documented (coupling.PumpPowerCoupling).
* The only coupled pump is Net3 pump 335; pump 10 (Lake source) is forced
  out of service and all Net3 pump time controls are removed, isolating the
  electricity -> pump 335 -> network pathway.
* All results are written to gitignored ``outputs/power_water/`` and never
  committed to the repository.
"""

from __future__ import annotations

from .config import ExperimentConfig
from .runner import ExperimentResult, run_experiment
from .fixtures import build_power_network, build_water_network, build_coupling

__all__ = [
    "ExperimentConfig",
    "ExperimentResult",
    "build_power_network",
    "build_water_network",
    "build_coupling",
    "run_experiment",
]
