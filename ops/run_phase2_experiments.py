"""Run the reproducible Phase 2 power->water experiment matrix.

Writes a single JSON artifact recording, for every experiment:

* benchmark identifiers and provenance (from the benchmark registry)
* power-network topology statistics derived from the active branches
* coupling configuration (pump -> electrical bus mappings)
* experiment configuration (horizon, timestep, outage/repair times, seed)
* isolated and coupled service/resilience metrics
* explicit status records for each case, including solver-limit failures
  that produce no metrics (they are recorded, never silently dropped)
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
from typing import Any, Optional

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
    classify_run_failure,
    run_experiment,
)
from inframesh.experiments.power_water.multi_pump import (
    ScenarioResult,
    run_scenario,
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
    # Same outage start, 12 h outage instead of 24 h. The 24 h outage is
    # kept in the baseline matrix so that both configurations are recorded
    # side by side; this case tests whether a shorter outage reaches the
    # repair step with a solvable hydraulic state on KY4.
    "short-outage-48h": ExperimentConfig(
        horizon_seconds=48 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=6 * 3600,
        repair_time_seconds=18 * 3600,
        seed=42,
    ),
}

# Setups run in isolated-vs-coupled mode with the baseline configuration.
COMPARATIVE_SETUPS = [
    "ieee30-net3",
    "ieee14-net3",
    "ieee118-net3",
    "ieee30-ky4",
    "ieee118-ky4",
]

# Setups additionally run with the shorter outage, where the KY4 solver
# limit does not apply.
SHORT_OUTAGE_SETUPS = [
    "ieee30-ky4",
    "ieee118-ky4",
]

# Setups run through the multi-pump scenario matrix (baseline config).
SCENARIO_SETUPS = [
    "ieee30-net3",
    "ieee30-ky4",
    "ieee30-ky4-multi",
]

# Setups additionally run through the scenario matrix with the shorter
# outage, which stays feasible on KY4.
SHORT_OUTAGE_SCENARIO_SETUPS = [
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
    setup_id: str, config_label: str, result: ExperimentResult
) -> dict[str, Any]:
    setup = result.setup
    return {
        "setup_id": setup_id,
        "kind": "isolated_vs_coupled",
        "status": "ok",
        "config_label": config_label,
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
        "status": "ok",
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


def _failure_record(
    setup_id: str,
    config_label: str,
    config: ExperimentConfig,
    error: Exception,
    scenario_id: Optional[str] = None,
) -> dict[str, Any]:
    """Record a run that could not produce metrics, without hiding it.

    A failed run is data: it marks a benchmark/config combination whose
    hydraulic state could not be solved through the requested window. It
    is recorded explicitly so no comparison silently drops a case, and
    the structured failure (when the runner produced one) keeps the
    failing timestep, the last valid timestep, the observed interval and
    any partial-interval metrics separate from full-horizon metrics.
    """
    setup = get_benchmark_setup(setup_id)
    failure = getattr(error, "failure", None)
    category = (
        failure.category.value
        if failure is not None
        else classify_run_failure(error).value
    )
    record: dict[str, Any] = {
        "setup_id": setup_id,
        "kind": "pump_scenario" if scenario_id else "isolated_vs_coupled",
        "status": "failed",
        "failure_category": category,
        "config_label": config_label,
        "scenario_id": scenario_id,
        "power_benchmark": asdict(setup.power_benchmark),
        "water_benchmark": asdict(setup.water_benchmark),
        "pump_mappings": [asdict(mapping) for mapping in setup.pump_mappings],
        "config": asdict(config),
        "error_type": type(error).__name__,
        "error": str(error),
    }
    if failure is not None:
        record["failure"] = failure.to_dict()
    return record


def _run_comparative(
    artifact: dict[str, Any], config_label: str, setup_ids: list[str]
) -> None:
    config = CONFIGS[config_label]
    for setup_id in setup_ids:
        print(f"[experiment:{config_label}] {setup_id}", flush=True)
        try:
            result = run_experiment(get_benchmark_setup(setup_id), config)
        except Exception as error:  # noqa: BLE001 - recorded, not swallowed
            artifact["experiments"].append(
                _failure_record(setup_id, config_label, config, error)
            )
        else:
            artifact["experiments"].append(
                _experiment_record(setup_id, config_label, result)
            )


def _run_scenarios(
    artifact: dict[str, Any], config_label: str, setup_ids: list[str]
) -> None:
    config = CONFIGS[config_label]
    for setup_id in setup_ids:
        print(f"[scenario matrix:{config_label}] {setup_id}", flush=True)
        setup = get_benchmark_setup(setup_id)
        records: list[dict[str, Any]] = []
        for scenario in standard_pump_scenarios(setup, config):
            try:
                result = run_scenario(setup, config, scenario)
            except Exception as error:  # noqa: BLE001 - recorded, not swallowed
                records.append(
                    _failure_record(
                        setup_id,
                        config_label,
                        config,
                        error,
                        scenario_id=scenario.scenario_id,
                    )
                )
            else:
                records.append(_scenario_record(setup_id, config, result))
        artifact["scenario_matrices"].append(
            {
                "setup_id": setup_id,
                "config_label": config_label,
                "config": asdict(config),
                "pump_mappings": [
                    asdict(mapping) for mapping in setup.pump_mappings
                ],
                "scenarios": records,
            }
        )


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

    _run_comparative(artifact, "baseline-48h", COMPARATIVE_SETUPS)
    _run_comparative(artifact, "short-outage-48h", SHORT_OUTAGE_SETUPS)
    _run_scenarios(artifact, "baseline-48h", SCENARIO_SETUPS)
    _run_scenarios(
        artifact, "short-outage-48h", SHORT_OUTAGE_SCENARIO_SETUPS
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
