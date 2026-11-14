"""Command-line interface for the power->water cascade experiment.

Writes run artefacts to the gitignored ``outputs/power_water/`` directory
and prints a numeric report to stdout. Generated results are never committed
to the repository.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Optional

from .config import ExperimentConfig
from .runner import ExperimentResult, run_experiment


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the electricity-to-water cascade experiment "
        "(isolated vs coupled).",
    )
    parser.add_argument(
        "--horizon-hours",
        type=float,
        default=48.0,
        help="Simulation horizon in hours (default 48).",
    )
    parser.add_argument(
        "--macro-step-minutes",
        type=float,
        default=60.0,
        help="Macro-step duration in minutes (default 60).",
    )
    parser.add_argument(
        "--outage-hour",
        type=float,
        default=6.0,
        help="Hour at which the supply line is removed (default 6).",
    )
    parser.add_argument(
        "--repair-hour",
        type=float,
        default=30.0,
        help="Hour at which the supply line is restored (default 30).",
    )
    parser.add_argument(
        "--output",
        default="outputs/power_water",
        help="Directory for generated run artefacts "
        "(default outputs/power_water, gitignored).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for deterministic runs (default 42).",
    )
    parser.add_argument(
        "--no-coupled",
        action="store_true",
        help="Run only the isolated mode (skip the coupled run).",
    )
    return parser


def _format_result(result: ExperimentResult) -> str:
    lines = [
        "Electricity-to-water cascade experiment",
        "=" * 45,
        f"Horizon:          {result.config.horizon_hours:.1f} h",
        f"Macro step:       {result.config.macro_step_seconds / 60:.0f} min",
        f"Outage:           t={result.config.outage_hour:.1f} h",
        f"Repair:           t={result.config.repair_hour:.1f} h",
        f"Pump rated load:  {result.config.rated_electrical_kw:.2f} kW",
        "",
        "Isolated mode (pump always on):",
        f"  power mean service: {result.isolated.power.mean_availability}",
        f"  water mean service: {result.isolated.water.mean_availability}",
        f"  water resilience:   {result.isolated.water.resilience_score}",
        "",
        "Coupled mode (power->pump 335 coupling):",
        f"  power mean service: {result.coupled.power.mean_availability}",
        f"  water mean service: {result.coupled.water.mean_availability}",
        f"  water resilience:   {result.coupled.water.resilience_score}",
        "",
        "Cascade impact (coupled - isolated):",
        f"  water cumulative deficit increase: "
        f"{result.water_additional_deficit} service-seconds",
        f"  water resilience loss:             {result.water_resilience_loss}",
        "",
        result.cascade_summary,
    ]
    return "\n".join(lines)


def _write_artefacts(
    result: ExperimentResult, output_dir: str
) -> None:
    """Write run artefacts to the output directory."""
    os.makedirs(output_dir, exist_ok=True)

    report = {
        "config": {
            "horizon_hours": result.config.horizon_hours,
            "macro_step_minutes": result.config.macro_step_seconds / 60.0,
            "outage_hour": result.config.outage_hour,
            "repair_hour": result.config.repair_hour,
            "rated_electrical_kw": result.config.rated_electrical_kw,
            "seed": result.config.seed,
        },
        "isolated": {
            "power_mean_service": result.isolated.power.mean_availability,
            "water_mean_service": result.isolated.water.mean_availability,
            "water_resilience": result.isolated.water.resilience_score,
            "water_cumulative_deficit": result.isolated.water.cumulative_deficit,
            "water_t90_seconds": result.isolated.water.t90_seconds,
        },
        "coupled": {
            "power_mean_service": result.coupled.power.mean_availability,
            "water_mean_service": result.coupled.water.mean_availability,
            "water_resilience": result.coupled.water.resilience_score,
            "water_cumulative_deficit": result.coupled.water.cumulative_deficit,
            "water_t90_seconds": result.coupled.water.t90_seconds,
        },
        "comparison": {
            "water_additional_deficit": result.water_additional_deficit,
            "water_resilience_loss": result.water_resilience_loss,
        },
        "manifest_hashes": {
            "isolated": result.isolated.manifest_hash,
            "coupled": result.coupled.manifest_hash,
        },
    }

    with open(os.path.join(output_dir, "experiment_report.json"), "w") as fh:
        json.dump(report, fh, indent=2)

    for mode in ("isolated", "coupled"):
        mode_result = getattr(result, mode)
        curve_points = [
            {
                "simulation_time": p.simulation_time,
                "availability": p.availability,
            }
            for p in mode_result.water_curve.points
        ]
        with open(
            os.path.join(output_dir, f"{mode}_water_service_curve.json"), "w"
        ) as fh:
            json.dump(curve_points, fh, indent=2)


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point.

    Returns the process exit code (0 on success).
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    config = ExperimentConfig(
        horizon_seconds=int(args.horizon_hours * 3600),
        macro_step_seconds=int(args.macro_step_minutes * 60),
        outage_time_seconds=int(args.outage_hour * 3600),
        repair_time_seconds=int(args.repair_hour * 3600),
        seed=args.seed,
        output_dir=args.output,
    )

    try:
        result = run_experiment(config)
    except Exception as exc:  # pragma: no cover - CLI boundary
        print(f"Experiment failed: {exc}", file=sys.stderr)
        return 1

    print(_format_result(result))

    if not args.no_coupled:
        _write_artefacts(result, args.output)
        print(f"\nArtefacts written to: {args.output}")

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
