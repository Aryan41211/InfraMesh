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
import subprocess
import sys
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
    list_benchmark_setups,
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

# Hard per-experiment timeout in seconds. A solver-backed experiment that
# blocks indefinitely (for example, a non-convergent WNTR hydraulic solve on
# KY4) must not block the whole matrix. When the timeout elapses the
# experiment subprocess is terminated and the case is recorded as a failure
# rather than silently dropped or allowed to hang.
EXPERIMENT_TIMEOUT_SECONDS = 600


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



def _run_in_subprocess(
    kind: str,
    setup_id: str,
    config_label: str,
    config: ExperimentConfig,
    timeout_seconds: int = EXPERIMENT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Run one experiment in an isolated subprocess with a hard timeout.

    Each experiment runs ``ops/_run_one_experiment.py`` as a separate
    process so that a solver that blocks indefinitely (for example, WNTR
    non-convergence on KY4) can be terminated without aborting the whole
    matrix.

    Returns the experiment result/failure dictionary. On timeout the
    subprocess is terminated and a structured ``experiment_timeout``
    failure record is returned instead of hanging.
    """
    cmd = [
        sys.executable,
        "ops/_run_one_experiment.py",
        "--kind",
        kind,
        "--setup-id",
        setup_id,
        "--config-label",
        config_label,
        "--horizon-seconds",
        str(config.horizon_seconds),
        "--macro-step-seconds",
        str(config.macro_step_seconds),
        "--outage-time-seconds",
        str(config.outage_time_seconds),
        "--repair-time-seconds",
        str(config.repair_time_seconds),
        "--seed",
        str(config.seed),
    ]

    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            cwd=None,
        )
    except subprocess.TimeoutExpired:
        return {
            "setup_id": setup_id,
            "kind": kind,
            "status": "failed",
            "failure_category": "experiment_timeout",
            "config_label": config_label,
            "config": {
                "horizon_seconds": config.horizon_seconds,
                "macro_step_seconds": config.macro_step_seconds,
                "outage_time_seconds": config.outage_time_seconds,
                "repair_time_seconds": config.repair_time_seconds,
                "seed": config.seed,
            },
            "error_type": "TimeoutExpired",
            "error": (
                f"Experiment did not complete within {timeout_seconds} seconds "
                f"and was terminated."
            ),
            "note": (
                "The unobserved remainder of the horizon was not measured "
                "and is not zero service."
            ),
        }

    if completed.returncode != 0:
        return {
            "setup_id": setup_id,
            "kind": kind,
            "status": "failed",
            "failure_category": "unexpected_software_error",
            "config_label": config_label,
            "config": {
                "horizon_seconds": config.horizon_seconds,
                "macro_step_seconds": config.macro_step_seconds,
                "outage_time_seconds": config.outage_time_seconds,
                "repair_time_seconds": config.repair_time_seconds,
                "seed": config.seed,
            },
            "error_type": "subprocess",
            "error": completed.stderr or f"subprocess exited {completed.returncode}",
        }

    return json.loads(completed.stdout)


def _run_comparative(
    artifact: dict[str, Any],
    config_label: str,
    setup_ids: list[str],
    timeout_seconds: int = EXPERIMENT_TIMEOUT_SECONDS,
) -> None:
    config = CONFIGS[config_label]
    for setup_id in setup_ids:
        print(f"[experiment:{config_label}] {setup_id}", flush=True)
        result = _run_in_subprocess(
            "comparative",
            setup_id,
            config_label,
            config,
            timeout_seconds=timeout_seconds,
        )
        artifact["experiments"].append(result)


def _run_scenarios(
    artifact: dict[str, Any],
    config_label: str,
    setup_ids: list[str],
    timeout_seconds: int = EXPERIMENT_TIMEOUT_SECONDS,
) -> None:
    config = CONFIGS[config_label]
    for setup_id in setup_ids:
        print(f"[scenario matrix:{config_label}] {setup_id}", flush=True)
        result = _run_in_subprocess(
            "scenario_matrix",
            setup_id,
            config_label,
            config,
            timeout_seconds=timeout_seconds,
        )
        artifact["scenario_matrices"].append(result)


def build_artifact(
    timeout_seconds: int = EXPERIMENT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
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

    _run_comparative(
        artifact, "baseline-48h", COMPARATIVE_SETUPS, timeout_seconds=timeout_seconds
    )
    _run_comparative(
        artifact,
        "short-outage-48h",
        SHORT_OUTAGE_SETUPS,
        timeout_seconds=timeout_seconds,
    )
    _run_scenarios(
        artifact,
        "baseline-48h",
        SCENARIO_SETUPS,
        timeout_seconds=timeout_seconds,
    )
    _run_scenarios(
        artifact,
        "short-outage-48h",
        SHORT_OUTAGE_SCENARIO_SETUPS,
        timeout_seconds=timeout_seconds,
    )

    return artifact


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        required=True,
        help="Path of the JSON artifact to write.",
    )
    parser.add_argument(
        "--experiment-timeout-seconds",
        type=int,
        default=EXPERIMENT_TIMEOUT_SECONDS,
        help=(
            "Hard per-experiment timeout in seconds. A solver-backed "
            "experiment that blocks longer than this is terminated and "
            "recorded as a failure rather than blocking the whole matrix."
        ),
    )
    args = parser.parse_args(argv)

    # Print registered setup ids for a quick reproducibility check.
    print("registered setups:", ", ".join(list_benchmark_setups()), flush=True)

    artifact = build_artifact(timeout_seconds=args.experiment_timeout_seconds)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(artifact, handle, indent=2)
        handle.write("\n")
    print(f"wrote {args.out}", flush=True)
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    sys.exit(main())
