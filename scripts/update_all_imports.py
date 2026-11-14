"""Script to update all import statements after moving to src/ layout."""

import re
from pathlib import Path

SRC_DIR = Path("src/inframesh")
TESTS_DIR = Path("tests")

# Mapping of old imports to new imports (source-first so we don't double-map)
IMPORT_REPLACEMENTS = [
    # Domain imports
    ("from domain.asset import", "from inframesh.domain.asset import"),
    ("from domain.dependency import", "from inframesh.domain.dependency import"),
    ("from domain.ids import", "from inframesh.domain.ids import"),
    ("from domain.port import", "from inframesh.domain.port import"),
    ("from domain.provenance import", "from inframesh.domain.provenance import"),
    ("from domain.serialization import", "from inframesh.domain.serialization import"),
    ("from domain.topology import", "from inframesh.domain.topology import"),
    ("from domain.units import", "from inframesh.domain.units import"),
    ("from domain.geospatial import", "from inframesh.domain.geospatial import"),
    ("from domain.graph import", "from inframesh.domain.graph import"),
    ("from domain.fixtures import", "from inframesh.domain.fixtures import"),
    
    # Adapters imports
    ("from adapters.base import", "from inframesh.adapters.base import"),
    ("from adapters.power import", "from inframesh.adapters.power import"),
    ("from adapters.power.power_adapter import", "from inframesh.adapters.power.power_adapter import"),
    ("from adapters.power.flow_assessment import", "from inframesh.adapters.power.flow_assessment import"),
    ("from adapters.water import", "from inframesh.adapters.water import"),
    ("from adapters.water.water_adapter import", "from inframesh.adapters.water.water_adapter import"),
    ("from adapters.water.hydraulic_assessment import", "from inframesh.adapters.water.hydraulic_assessment import"),
    ("from adapters.transport import", "from inframesh.adapters.transport import"),
    ("from adapters.transport.transport_adapter import", "from inframesh.adapters.transport.transport_adapter import"),
    ("from adapters.transport.accessibility import", "from inframesh.adapters.transport.accessibility import"),
    
    # Simulation imports
    ("from simulation.coordinator import", "from inframesh.simulation.coordinator import"),
    ("from simulation.event import", "from inframesh.simulation.event import"),
    ("from simulation.event_queue import", "from inframesh.simulation.event_queue import"),
    ("from simulation.run_manifest import", "from inframesh.simulation.run_manifest import"),
    
    # Coupling imports
    ("from coupling.contracts import", "from inframesh.coupling.contracts import"),
    ("from coupling.pump_power import", "from inframesh.coupling.pump_power import"),
    
    # Recovery imports
    ("from recovery.policy import", "from inframesh.recovery.policy import"),
    ("from recovery.repair_task import", "from inframesh.recovery.repair_task import"),
    ("from recovery.repair_resource import", "from inframesh.recovery.repair_resource import"),
    ("from recovery.scheduler import", "from inframesh.recovery.scheduler import"),
    
    # Metrics imports
    ("from metrics.service_curve import", "from inframesh.metrics.service_curve import"),
    ("from metrics.resilience import", "from inframesh.metrics.resilience import"),
    ("from metrics.t90 import", "from inframesh.metrics.t90 import"),
    ("from metrics.deficit import", "from inframesh.metrics.deficit import"),
    ("from metrics.sensitivity import", "from inframesh.metrics.sensitivity import"),
    ("from metrics.monte_carlo import", "from inframesh.metrics.monte_carlo import"),
    
    # Scenarios imports
    ("from scenarios.runner import", "from inframesh.scenarios.runner import"),
    ("from scenarios.scenario import", "from inframesh.scenarios.scenario import"),
    
    # Experiments imports
    ("from experiments.power_water.config import", "from inframesh.experiments.power_water.config import"),
    ("from experiments.power_water.runner import", "from inframesh.experiments.power_water.runner import"),
    ("from experiments.power_water.fixtures import", "from inframesh.experiments.power_water.fixtures import"),
    ("from experiments.power_water.sensitivity import", "from inframesh.experiments.power_water.sensitivity import"),
    ("from experiments.power_water.uncertainty import", "from inframesh.experiments.power_water.uncertainty import"),
    ("from experiments.power_water.interaction import", "from inframesh.experiments.power_water.interaction import"),
    ("from experiments.power_water.recovery import", "from inframesh.experiments.power_water.recovery import"),
    ("from experiments.power_water.cli import", "from inframesh.experiments.power_water.cli import"),
    
    # API imports
    ("from api.main import", "from inframesh.api.main import"),
    ("from api.routes.assets import", "from inframesh.api.routes.assets import"),
    ("from api.routes.metrics import", "from inframesh.api.routes.metrics import"),
    ("from api.routes.recovery import", "from inframesh.api.routes.recovery import"),
    ("from api.routes.scenarios import", "from inframesh.api.routes.scenarios import"),
    ("from api.routes.simulations import", "from inframesh.api.routes.simulations import"),
    
    # Dependencies imports
    ("from dependencies.evaluator import", "from inframesh.dependencies.evaluator import"),
    ("from dependencies.response import", "from inframesh.dependencies.response import"),
]

def update_file_imports(filepath: Path) -> bool:
    """Update imports in a file. Returns True if any changes were made."""
    content = filepath.read_text(encoding="utf-8")
    original = content
    
    for old_import, new_import in IMPORT_REPLACEMENTS:
        content = content.replace(old_import, new_import)
    
    if content != original:
        filepath.write_text(content, encoding="utf-8")
        return True
    return False

def main():
    updated = 0
    
    # Update source files
    for src_file in SRC_DIR.rglob("*.py"):
        if update_file_imports(src_file):
            updated += 1
            print(f"Updated source: {src_file}")
    
    # Update test files
    for test_file in TESTS_DIR.rglob("*.py"):
        if update_file_imports(test_file):
            updated += 1
            print(f"Updated test: {test_file}")
    
    print(f"\nUpdated {updated} files total")

if __name__ == "__main__":
    main()
