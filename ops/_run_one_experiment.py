"""Run one Phase 2 experiment in an isolated subprocess.

This helper exists so that the Phase 2 matrix runner can enforce a hard,
per-experiment timeout. A single solver-backed experiment that blocks
indefinitely (for example, a non-convergent WNTR hydraulic solve on KY4)
must not block the whole matrix.

It prints a single JSON object to stdout describing either a successful
experiment result or a structured failure, then exits.
"""

from __future__ import annotations

import json
import sys
from typing import Any

# Ensure the repository ``src`` layout is importable when launched from the
# repo root or from ``ops/``.
sys.path.insert(0, "src")

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import get_benchmark_setup
from inframesh.experiments.power_water.generic_runner import (
    ExperimentRunFailure,
    classify_run_failure,
    run_experiment,
)
from inframesh.experiments.power_water.multi_pump import (
    run_scenario,
    standard_pump_scenarios,
)


def _failure_dict(
    setup_id: str,
    config_label: str,
    config: ExperimentConfig,
    error: BaseException,
    scenario_id: str | None = None,
) -> dict[str, Any]:
    """Build a structured failure record without hiding the failure."""
    from inframesh.experiments.power_water.generic_fixtures import (
        get_benchmark_setup as _gbs,
    )

    setup = _gbs(setup_id)
    failure = getattr(error, "failure", None)
    category = (
        failure.category.value if failure is not None else classify_run_failure(error).value
    )
    record: dict[str, Any] = {
        "setup_id": setup_id,
        "kind": "pump_scenario" if scenario_id else "isolated_vs_coupled",
        "status": "failed",
        "failure_category": category,
        "config_label": config_label,
        "scenario_id": scenario_id,
        "power_benchmark": {
            "name": setup.power_benchmark.name,
            "source": setup.power_benchmark.source,
            "license": setup.power_benchmark.license,
        },
        "water_benchmark": {
            "name": setup.water_benchmark.name,
            "source": setup.water_benchmark.source,
            "license": setup.water_benchmark.license,
        },
        "config": {
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "outage_time_seconds": config.outage_time_seconds,
            "repair_time_seconds": config.repair_time_seconds,
            "seed": config.seed,
        },
        "error_type": type(error).__name__,
        "error": str(error),
    }
    if failure is not None:
        record["failure"] = failure.to_dict()
    return record


def run_comparative(
    setup_id: str, config_label: str, config: ExperimentConfig
) -> dict[str, Any]:
    """Run one isolated-vs-coupled experiment in this process."""
    setup = get_benchmark_setup(setup_id)
    result = run_experiment(setup, config)
    return {
        "setup_id": setup_id,
        "kind": "isolated_vs_coupled",
        "status": "ok",
        "config_label": config_label,
        "power_benchmark": {
            "name": setup.power_benchmark.name,
            "source": setup.power_benchmark.source,
            "license": setup.power_benchmark.license,
        },
        "water_benchmark": {
            "name": setup.water_benchmark.name,
            "source": setup.water_benchmark.source,
            "license": setup.water_benchmark.license,
        },
        "line_index": setup.line_index,
        "pump_mappings": [
            {
                "coupling_id": m.coupling_id,
                "bus_index": m.bus_index,
                "pump_label": m.pump_label,
                "pump_hydraulic_kw": m.pump_hydraulic_kw,
                "pump_flow_m3s": m.pump_flow_m3s,
                "pump_head_m": m.pump_head_m,
            }
            for m in setup.pump_mappings
        ],
        "config": {
            "horizon_seconds": result.config.horizon_seconds,
            "macro_step_seconds": result.config.macro_step_seconds,
            "outage_time_seconds": result.config.outage_time_seconds,
            "repair_time_seconds": result.config.repair_time_seconds,
            "seed": result.config.seed,
        },
        "isolated": {
            "power": {
                "mean_availability": result.isolated.power.mean_availability,
                "min_availability": result.isolated.power.min_availability,
                "max_deficit": result.isolated.power.max_deficit,
                "average_deficit": result.isolated.power.average_deficit,
                "cumulative_deficit": result.isolated.power.cumulative_deficit,
                "resilience_score": result.isolated.power.resilience_score,
                "t90_seconds": result.isolated.power.t90_seconds,
                "t90_recovered": result.isolated.power.t90_recovered,
            },
            "water": {
                "mean_availability": result.isolated.water.mean_availability,
                "min_availability": result.isolated.water.min_availability,
                "max_deficit": result.isolated.water.max_deficit,
                "average_deficit": result.isolated.water.average_deficit,
                "cumulative_deficit": result.isolated.water.cumulative_deficit,
                "resilience_score": result.isolated.water.resilience_score,
                "t90_seconds": result.isolated.water.t90_seconds,
                "t90_recovered": result.isolated.water.t90_recovered,
            },
            "manifest_hash": result.isolated.manifest_hash,
        },
        "coupled": {
            "power": {
                "mean_availability": result.coupled.power.mean_availability,
                "min_availability": result.coupled.power.min_availability,
                "max_deficit": result.coupled.power.max_deficit,
                "average_deficit": result.coupled.power.average_deficit,
                "cumulative_deficit": result.coupled.power.cumulative_deficit,
                "resilience_score": result.coupled.power.resilience_score,
                "t90_seconds": result.coupled.power.t90_seconds,
                "t90_recovered": result.coupled.power.t90_recovered,
            },
            "water": {
                "mean_availability": result.coupled.water.mean_availability,
                "min_availability": result.coupled.water.min_availability,
                "max_deficit": result.coupled.water.max_deficit,
                "average_deficit": result.coupled.water.average_deficit,
                "cumulative_deficit": result.coupled.water.cumulative_deficit,
                "resilience_score": result.coupled.water.resilience_score,
                "t90_seconds": result.coupled.water.t90_seconds,
                "t90_recovered": result.coupled.water.t90_recovered,
            },
            "manifest_hash": result.coupled.manifest_hash,
        },
        "water_resilience_loss": result.water_resilience_loss,
        "water_additional_deficit": result.water_additional_deficit,
    }


def run_scenario_matrix(
    setup_id: str, config_label: str, config: ExperimentConfig
) -> dict[str, Any]:
    """Run one pump-scenario matrix entry in this process."""
    setup = get_benchmark_setup(setup_id)
    records = []
    for scenario in standard_pump_scenarios(setup, config):
        try:
            result = run_scenario(setup, config, scenario)
            records.append(
                {
                    "setup_id": setup_id,
                    "kind": "pump_scenario",
                    "status": "ok",
                    "scenario_id": result.scenario.scenario_id,
                    "description": result.scenario.description,
                    "use_power_line_outage": result.scenario.use_power_line_outage,
                    "pump_outages": [
                        {
                            "pump_label": o.pump_label,
                            "outage_time_seconds": o.outage_time_seconds,
                            "repair_time_seconds": o.repair_time_seconds,
                        }
                        for o in result.scenario.pump_outages
                    ],
                    "config": {
                        "horizon_seconds": result.config.horizon_seconds,
                        "macro_step_seconds": result.config.macro_step_seconds,
                        "outage_time_seconds": result.config.outage_time_seconds,
                        "repair_time_seconds": result.config.repair_time_seconds,
                        "seed": result.config.seed,
                    },
                    "water": {
                        "mean_availability": result.water.mean_availability,
                        "min_availability": result.water.min_availability,
                        "max_deficit": result.water.max_deficit,
                        "average_deficit": result.water.average_deficit,
                        "cumulative_deficit": result.water.cumulative_deficit,
                        "resilience_score": result.water.resilience_score,
                        "t90_seconds": result.water.t90_seconds,
                        "t90_recovered": result.water.t90_recovered,
                    },
                    "power": {
                        "mean_availability": result.power.mean_availability,
                        "min_availability": result.power.min_availability,
                        "max_deficit": result.power.max_deficit,
                        "average_deficit": result.power.average_deficit,
                        "cumulative_deficit": result.power.cumulative_deficit,
                        "resilience_score": result.power.resilience_score,
                        "t90_seconds": result.power.t90_seconds,
                        "t90_recovered": result.power.t90_recovered,
                    },
                    "events_processed": result.events_processed,
                    "manifest_hash": result.manifest_hash,
                }
            )
        except Exception as error:  # noqa: BLE001 - recorded, not swallowed
            records.append(
                _failure_dict(setup_id, config_label, config, error, scenario.scenario_id)
            )
    return {
        "setup_id": setup_id,
        "config_label": config_label,
        "config": {
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "outage_time_seconds": config.outage_time_seconds,
            "repair_time_seconds": config.repair_time_seconds,
            "seed": config.seed,
        },
        "pump_mappings": [
            {
                "coupling_id": m.coupling_id,
                "bus_index": m.bus_index,
                "pump_label": m.pump_label,
                "pump_hydraulic_kw": m.pump_hydraulic_kw,
                "pump_flow_m3s": m.pump_flow_m3s,
                "pump_head_m": m.pump_head_m,
            }
            for m in setup.pump_mappings
        ],
        "scenarios": records,
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kind",
        required=True,
        choices=("comparative", "scenario_matrix"),
        help="Experiment mode to run.",
    )
    parser.add_argument("--setup-id", required=True)
    parser.add_argument("--config-label", required=True)
    parser.add_argument("--horizon-seconds", type=int, required=True)
    parser.add_argument("--macro-step-seconds", type=int, required=True)
    parser.add_argument("--outage-time-seconds", type=int, required=True)
    parser.add_argument("--repair-time-seconds", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args(argv)

    config = ExperimentConfig(
        horizon_seconds=args.horizon_seconds,
        macro_step_seconds=args.macro_step_seconds,
        outage_time_seconds=args.outage_time_seconds,
        repair_time_seconds=args.repair_time_seconds,
        seed=args.seed,
    )

    try:
        if args.kind == "comparative":
            result = run_comparative(args.setup_id, args.config_label, config)
        else:
            result = run_scenario_matrix(args.setup_id, args.config_label, config)
    except ExperimentRunFailure as error:
        result = _failure_dict(
            args.setup_id,
            args.config_label,
            config,
            error,
        )
    except Exception as error:  # noqa: BLE001 - recorded, not swallowed
        result = _failure_dict(
            args.setup_id,
            args.config_label,
            config,
            error,
        )

    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    raise SystemExit(main())
