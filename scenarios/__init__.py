"""InfraMesh scenario module.

Defines scenario specifications and runners for executing isolated
(independent-sector) vs coupled (dependency-aware) simulation runs,
per scenarios/mvp_scenario_spec.md.
"""

from .scenario import Scenario, ScenarioEvent, ScenarioRun
from .runner import ScenarioRunner, ComparisonResult

__all__ = [
    "Scenario",
    "ScenarioEvent",
    "ScenarioRun",
    "ScenarioRunner",
    "ComparisonResult",
]
