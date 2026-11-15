"""Run the reproducible Phase 2 power->water experiment matrix.

Writes a single JSON artifact recording, for every experiment:

* benchmark identifiers and provenance (from the benchmark registry)
* power-network topology statistics derived from the active branches
* coupling configuration (pump -> electrical bus mappings)
* experiment configuration (horizon, timestep, outage/repair times, seed)
* isolated and coupled service/resilience metrics
* run manifest hashes
* solver and package versions

Usage (from the repository root, with ``src`` on ``PYTHONPATH``)::

    python ops/run_phase2_experiments.py --out phase2_results.json

The script is deterministic for a fixed seed and fixed package versions.
It is intentionally not part of the test suite: it takes tens of minutes
because every experiment solves the real pandapower and WNTR models.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

import networkx as nx
import numpy as np
import pandapower as pp
import scipy
import wntr

from inframesh.experiments.benchmark_registry import BENCHMARKS
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import (
    get_benchmark_setup,
    list_benchmark_setups,
)
from inframesh.experiments.power_water.generic_runner import (
    ExperimentResult,
    run_experiment,
)
from inframesh.experiments.power_water.multi_pump import (
    ScenarioResult,
    run_scenario_matrix,
    standard_pump_scenarios,
)

# Experiment configurations used by Phase 2. All are explicit so the
# artifact is reproducible without reading code defaults.
CONFIGS: dict[str, ExperimentConfig] = {
    "baseline-48h": ExperimentConfig(
        horizon_seconds=48 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=6 * 3600,
        repair_time_seconds=30 * 3600,
        seed=42,
    ),
}

# Setups run in isolated-vs-coupled mode.
COMPARATIVE_SETUPS = [
    "ieee30-net3",
    "ieee14-net3",
    "ieee118-net3",
    "ieee30-ky4",
    "ieee118-ky4",
]

# Setups run through the multi-pump scenario matrix.
SCENARIO_SETUPS = [
    "ieee30-net3",
    "ieee30-ky4",
    "ieee30-ky4-multi",
]


def _power_topology(benchmark_id: str) -> dict[str, Any]:
    """Return topology statistics for a pandapower benchmark."""
    constructor = {
        "ieee-14-bus": pp.networks.case14,
        "ieee-30-bus": pp.networks.case30,
        "ieee-118-bus": pp.networks.case118,
    }.get(benchmark_id)
    if constructor is None:
        return {}

    net = constructor()
    graph = nx.Graph()
    graph.add_nodes_from(int(bus) for bus in net.bus.index)
    for _, line in net.line.iterrows():
        if line.in_service:
            graph.add_edge(int(line.from_bus), int(line.to_bus))
    for _, trafo in net.trafo.iterrows():
        if trafo.in_service:
            graph.add_edge(int(trafo.hv_bus), int(trafo.lv_bus))

    components = nx.number_connected_components(graph)
    cycle_rank = graph.number_of_edges() - graph.number_of_nodes() + components
    degree = dict(graph.degree())
    return {
        "source": "pandapower network, active branches only",
        "buses": int(len(net.bus)),
        "lines": int(len(net.line)),
        "transformers": int(len(net.trafo)),
        "graph_nodes": int(graph.number_of_nodes()),
        "graph_edges": int(graph.number_of_edges()),
        "connected_components": int(components),
        "cycle_rank": int(cycle_rank),
        "average_degree": round(
            sum(degree.values()) / graph.number_of_nodes(), 4
        ),
        "bridge_edges": int(len(list(nx.bridges(graph)))),
        "classification": (
            "radial (tree)" if cycle_rank == 0 else "meshed (has cycles)"
        ),
    }


def _water_topology(setup) -> dict[str, Any]:
    """Return counts for the water network actually built for the setup."""
    config = CONFIGS["baseline-48h"]
    water = setup.build_water(config)
    wn = water._template_wn
    if wn is None:  # pragma: no cover - defensive
        return {}
    return {
        "junctions": len(wn.junction_name_list),
        "reservoirs": len(wn.reservoir_name_list),
        "tanks": len(wn.tank_name_list),
        "pipes": len(wn.pipe_name_list),
        "pumps": len(wn.pump_name_list),
        "valves": len(wn.valve_name_list),
    }


def _domain_metrics(metrics) -> dict[str, Any]:
    return asdict(metrics)


def _experiment_record(
    setup_id: str, result: ExperimentResult
) -> dict[str, Any]:
    setup = result.setup
    return {
        "setup_id": setup_id,
        "kind": "isolated_vs_coupled",
        "power_benchmark": asdict(setup.power_benchmark),
        "water_benchmark": asdict(setup.water_benchmark),
        "power_topology": _power_topology(setup.power_benchmark.id),
        "water_topology": _water_topology(setup),
        "line_index": setup.line_index,
        "pump_mappings": [asdict(mapping) for mapping in setup.pump_mappings],
        "config": asdict(result.config),
        "isolated": {
            "power": _domain_metrics(result.isolated.power),
            "water": _domain_metrics(result.isolated.water),
            "manifest_hash": result.isolated.manifest_hash,
        },
        "coupled": {
            "power": _domain_metrics(result.coupled.power),
            "water": _domain_metrics(result.coupled.water),
            "manifest_hash": result.coupled.manifest_hash,
        },
        "water_resilience_loss": result.water_resilience_loss,
        "water_additional_deficit": result.water_additional_deficit,
    }


def _scenario_record(
    setup_id: str, config: ExperimentConfig, result: ScenarioResult
) -> dict[str, Any]:
    return {
        "setup_id": setup_id,
        "kind": "pump_scenario",
        "scenario_id": result.scenario.scenario_id,
        "description": result.scenario.description,
        "use_power_line_outage": result.scenario.use_power_line_outage,
        "pump_outages": [
            asdict(outage) for outage in result.scenario.pump_outages
        ],
        "config": asdict(config),
        "water": _domain_metrics(result.water),
        "power": _domain_metrics(result.power),
        "events_processed": result.events_processed,
        "manifest_hash": result.manifest_hash,
    }


def build_artifact() -> dict[str, Any]:
    """Run every configured experiment and return the JSON-serialisable artifact."""
    artifact: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "phase": "research-validation-phase-2",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": {
            "pandapower": pp.__version__,
            "wntr": wntr.__version__,
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "networkx": nx.__version__,
        },
        "benchmarks": {
            benchmark_id: {
                "name": BENCHMARKS[benchmark_id].name,
                "source": BENCHMARKS[benchmark_id].source,
                "license": BENCHMARKS[benchmark_id].license,
            }
            for benchmark_id in sorted(BENCHMARKS)
        },
        "experiments": [],
        "scenario_matrices": [],
    }

    config = CONFIGS["baseline-48h"]
    for setup_id in COMPARATIVE_SETUPS:
        print(f"[experiment] {setup_id}", flush=True)
        result = run_experiment(get_benchmark_setup(setup_id), config)
        artifact["experiments"].append(_experiment_record(setup_id, result))

    for setup_id in SCENARIO_SETUPS:
        print(f"[scenario matrix] {setup_id}", flush=True)
        setup = get_benchmark_setup(setup_id)
        scenarios = standard_pump_scenarios(setup, config)
        results = run_scenario_matrix(setup, config, scenarios)
        artifact["scenario_matrices"].append(
            {
                "setup_id": setup_id,
                "config": asdict(config),
                "pump_mappings": [
                    asdict(mapping) for mapping in setup.pump_mappings
                ],
                "scenarios": [
                    _scenario_record(setup_id, config, result)
                    for result in results
                ],
            }
        )

    return artifact


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        required=True,
        help="Path of the JSON artifact to write.",
    )
    args = parser.parse_args(argv)

    # Print registered setup ids for a quick reproducibility check.
    print("registered setups:", ", ".join(list_benchmark_setups()), flush=True)

    artifact = build_artifact()
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(artifact, handle, indent=2)
        handle.write("\n")
    print(f"wrote {args.out}", flush=True)
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    sys.exit(main())
