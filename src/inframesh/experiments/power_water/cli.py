"""Command-line interface for the power->water cascade experiment.

Writes run artefacts to the gitignored ``outputs/power_water/`` directory
and prints a numeric report to stdout. Generated results are never committed
to the repository.

Every CLI execution also creates a canonical :class:`~inframesh.experiments.run_record.ExperimentRunRecord`
via the shared experiment execution service, so the run is durable and
traceable across process restarts regardless of entry point.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from typing import Optional

from ..reproducibility import (
    build_provenance,
    current_git_sha,
    python_environment_snapshot,
    write_dependency_lock_snapshot,
    write_provenance,
)
from inframesh.artifacts.service import ArtifactNotFoundError, register_artifact
from ..identity import (
    compute_artifact_hashes,
    stable_hash,
)
from ..run_service import (
    build_run_record,
    complete_run,
    fail_run,
    register_run,
    start_run,
)
from .config import ExperimentConfig
from .runner import ExperimentResult, run_experiment
from .uncertainty import (
    UNCERTAIN_PARAMETERS,
    UncertaintyResult,
    run_uncertainty_quantification,
)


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

    # Uncertainty quantification subcommand.
    subparsers = parser.add_subparsers(dest="command")
    unc_parser = subparsers.add_parser(
        "uncertainty",
        help="Run Monte Carlo uncertainty quantification on the "
        "power->water cascade experiment.",
    )
    unc_parser.add_argument(
        "--samples",
        type=int,
        default=100,
        help="Number of Monte Carlo trials (default 100).",
    )
    unc_parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Master random seed for deterministic runs (default 42).",
    )
    unc_parser.add_argument(
        "--no-baseline",
        action="store_true",
        help="Skip the deterministic baseline reference case.",
    )
    unc_parser.add_argument(
        "--output",
        default="outputs/power_water",
        help="Directory for generated run artefacts "
        "(default outputs/power_water, gitignored).",
    )
    return parser


def _build_rerun_command(args: argparse.Namespace) -> str:
    """Return an explicit CLI command for the effective run arguments.

    Using parsed arguments instead of the default provenance string keeps
    artefacts for bounded or custom runs reproducible.
    """
    return " ".join(
        [
            "python -m inframesh.experiments.power_water.cli",
            f"--horizon-hours {args.horizon_hours:g}",
            f"--macro-step-minutes {args.macro_step_minutes:g}",
            f"--outage-hour {args.outage_hour:g}",
            f"--repair-hour {args.repair_hour:g}",
            f"--seed {args.seed}",
            f"--output {args.output}",
            "--no-coupled" if args.no_coupled else "",
        ]
    ).replace("  ", " ").strip()


def _config_hash(config: ExperimentConfig) -> str:
    """Return a deterministic SHA-256 of the experiment configuration.

    Volatile fields (timestamps, output directory) are excluded so that
    semantically identical configurations produce the same hash.
    """
    from dataclasses import asdict, is_dataclass

    config_data = asdict(config) if is_dataclass(config) else config
    # Exclude volatile/runtime fields from the identity hash.
    config_data.pop("output_dir", None)
    config_data.pop("provenance", None)
    return stable_hash({"config": config_data, "inputs": {}})


def _format_uncertainty_result(result: UncertaintyResult) -> str:
    """Format the uncertainty quantification result for CLI output."""
    lines = [
        "Monte Carlo uncertainty quantification",
        "=" * 45,
        f"Trials attempted:   {result.n_trials}",
        f"Trials successful:  {result.n_successful}",
        f"Trials failed:      {result.n_failed}",
        f"Master seed:        {result.master_seed}",
        "",
        "Uncertain parameters:",
    ]
    for name, spec in UNCERTAIN_PARAMETERS.items():
        lines.append(
            f"  {name}: uniform[{spec.min_value / 3600:.0f}h, "
            f"{spec.max_value / 3600:.0f}h] "
            f"(baseline: {spec.baseline / 3600:.0f}h)"
        )
    lines.extend(
        [
            "",
            "Statistical summary (coupled-mode water resilience):",
            "-" * 45,
            f"  Mean:                   {result.mean_water_resilience:.4f}",
            f"  Median:                 {result.median_water_resilience:.4f}",
            f"  Std deviation:          {result.std_water_resilience:.4f}",
            f"  Variance:               {result.var_water_resilience:.4f}",
            f"  Standard error:         {result.se_water_resilience:.4f}",
            f"  Min:                    {result.min_water_resilience:.4f}",
            f"  Max:                    {result.max_water_resilience:.4f}",
            f"  5th percentile:         {result.q5_water_resilience:.4f}",
            f"  25th percentile:        {result.q25_water_resilience:.4f}",
            f"  75th percentile:        {result.q75_water_resilience:.4f}",
            f"  95th percentile:        {result.q95_water_resilience:.4f}",
            f"  IQR:                    {result.iqr_water_resilience:.4f}",
            f"  95% CI (Student-t):     "
            f"[{result.ci_95_water_resilience[0]:.4f}, "
            f"{result.ci_95_water_resilience[1]:.4f}]",
            "",
            "Threshold probabilities:",
            f"  P(resilience < 0.5):    {result.probability_below_0_5:.4f} "
            f"95% CI [{result.ci_95_prob_below_0_5[0]:.4f}, "
            f"{result.ci_95_prob_below_0_5[1]:.4f}]",
            f"  P(resilience < 0.7):    {result.probability_below_0_7:.4f} "
            f"95% CI [{result.ci_95_prob_below_0_7[0]:.4f}, "
            f"{result.ci_95_prob_below_0_7[1]:.4f}]",
            f"  P(resilience < 0.9):    {result.probability_below_0_9:.4f} "
            f"95% CI [{result.ci_95_prob_below_0_9[0]:.4f}, "
            f"{result.ci_95_prob_below_0_9[1]:.4f}]",
            "",
        ],
    )

    if result.baseline_resilience is not None:
        lines.extend(
            [
                "Baseline reference (deterministic, not in MC sample):",
                "-" * 45,
                f"  Resilience:    {result.baseline_resilience:.4f}",
                f"  Mean service:  {result.baseline_mean_service:.4f}",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "Baseline reference: not available (solver failure)",
                "",
            ]
        )

    return "\n".join(lines)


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
    result: ExperimentResult, output_dir: str, rerun_command: str, run_id: str
) -> None:
    """Write run artefacts to the output directory and register them with the canonical run record."""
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

    provenance = build_provenance(
        config=result.config,
        inputs={
            "declared_provenance": result.config.provenance,
            "input_benchmarks": ["IEEE 30-bus power", "Net3 water"],
        },
        environment=python_environment_snapshot(),
        rerun_command=rerun_command,
    )
    report["provenance"] = provenance

    with open(os.path.join(output_dir, "experiment_report.json"), "w") as fh:
        json.dump(report, fh, indent=2)

    with open(os.path.join(output_dir, "experiment_report.json"), "w") as fh:
        json.dump(report, fh, indent=2)

    try:
        register_artifact(
            run_id=run_id,
            logical_name="experiment_report.json",
            content=json.dumps(report, indent=2).encode("utf-8"),
            media_type="application/json",
            artifact_type="report",
            config_hash=result.config.config_hash if hasattr(result.config, "config_hash") else None,
            code_revision=None,
            random_seed=result.config.seed,
            metric_version=None,
            source_pathway="cli",
            storage_root=output_dir,
        )
    except ArtifactNotFoundError:
        pass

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

        try:
            register_artifact(
                run_id=run_id,
                logical_name=f"{mode}_water_service_curve.json",
                content=json.dumps(curve_points, indent=2).encode("utf-8"),
                media_type="application/json",
                artifact_type="service_curve",
                config_hash=result.config.config_hash if hasattr(result.config, "config_hash") else None,
                code_revision=None,
                random_seed=result.config.seed,
                metric_version=None,
                source_pathway="cli",
                storage_root=output_dir,
            )
        except ArtifactNotFoundError:
            pass

    write_provenance(output_dir, provenance)
    write_dependency_lock_snapshot(output_dir)

    # Register provenance and dependency lock artefacts.
    try:
        register_artifact(
            run_id=run_id,
            logical_name="provenance.json",
            content=json.dumps(provenance, indent=2).encode("utf-8"),
            media_type="application/json",
            artifact_type="provenance",
            config_hash=result.config.config_hash if hasattr(result.config, "config_hash") else None,
            code_revision=None,
            random_seed=result.config.seed,
            metric_version=None,
            source_pathway="cli",
            storage_root=output_dir,
        )
    except ArtifactNotFoundError:
        pass

    # Register dependency lock snapshot if it exists.
    for lock_name in ("requirements.lock", "requirements.txt"):
        lock_path = os.path.join(output_dir, lock_name)
        if os.path.isfile(lock_path):
            with open(lock_path, "rb") as fh:
                lock_content = fh.read()
            register_artifact(
                run_id=run_id,
                logical_name=lock_name,
                content=lock_content,
                media_type="text/plain",
                artifact_type="dependency_lock",
                config_hash=result.config.config_hash if hasattr(result.config, "config_hash") else None,
                code_revision=None,
                random_seed=result.config.seed,
                metric_version=None,
                source_pathway="cli",
                storage_root=output_dir,
            )
            break


def _run_cli_experiment(
    args: argparse.Namespace,
) -> tuple[ExperimentResult, str]:
    """Run the power->water experiment with canonical run-record persistence.

    Creates one canonical :class:`ExperimentRunRecord` for the CLI execution,
    persists lifecycle transitions (created -> running -> completed/failed),
    associates generated artefacts, and returns the result together with the
    stable run ID.

    Returns:
        Tuple of ``(ExperimentResult, run_id)``.
    """
    config = ExperimentConfig(
        horizon_seconds=int(args.horizon_hours * 3600),
        macro_step_seconds=int(args.macro_step_minutes * 60),
        outage_time_seconds=int(args.outage_hour * 3600),
        repair_time_seconds=int(args.repair_hour * 3600),
        seed=args.seed,
        output_dir=args.output,
    )

    run_id = f"run:cli:{uuid.uuid4()}"
    benchmark_id = "ieee-30-bus:wntr-net3"
    scenario_id = "power_water_cascade_coupled"
    config_hash = _config_hash(config)
    code_revision = current_git_sha()
    started_at_utc = datetime.now(timezone.utc).isoformat()

    provenance = build_provenance(
        config=config,
        inputs={
            "declared_provenance": config.provenance,
            "input_benchmarks": ["IEEE 30-bus power", "Net3 water"],
        },
        environment=None,
        rerun_command=_build_rerun_command(args),
        entry_point="inframesh.experiments.power_water.cli:main",
    )

    record = build_run_record(
        run_id=run_id,
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        config_hash=config_hash,
        random_seed=config.seed,
        horizon_seconds=config.horizon_seconds,
        macro_step_seconds=config.macro_step_seconds,
        scenario_hash=config.provenance,
        policy_id=None,
        code_revision=code_revision,
        working_tree_dirty=None,
        provenance=provenance,
        rerun_command=_build_rerun_command(args),
        entry_point="inframesh.experiments.power_water.cli:main",
        started_at_utc=started_at_utc,
    )

    # Persist the created record and advance to running before execution.
    register_run(record)
    start_run(run_id)

    completed_at_utc: Optional[str] = None
    try:
        result = run_experiment(config)
        completed_at_utc = datetime.now(timezone.utc).isoformat()
    except Exception as exc:  # pragma: no cover - CLI boundary
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        fail_run(
            run_id,
            completed_at_utc=completed_at_utc,
            failure_category="ExperimentError",
            error_message=str(exc),
        )
        print(f"Experiment failed: {exc}", file=sys.stderr)
        raise

    # Write artefacts and compute their content hashes.
    artifact_hashes: dict[str, str] = {}
    if not args.no_coupled:
        try:
            _write_artefacts(result, args.output, _build_rerun_command(args), run_id)
            artifact_hashes = compute_artifact_hashes(args.output)
        except ArtifactNotFoundError:
            # Run record may not exist (e.g., during testing where register_run
            # is mocked). Artefact registration is secondary; the experiment
            # itself has already completed and been recorded.
            pass

    metric_results = {
        "isolated_water_resilience": result.isolated.water.resilience_score,
        "coupled_water_resilience": result.coupled.water.resilience_score,
        "water_resilience_loss": result.water_resilience_loss,
        "water_additional_deficit": result.water_additional_deficit,
        "isolated_power_mean_service": result.isolated.power.mean_availability,
        "coupled_power_mean_service": result.coupled.power.mean_availability,
        "isolated_water_mean_service": result.isolated.water.mean_availability,
        "coupled_water_mean_service": result.coupled.water.mean_availability,
    }

    complete_run(
        run_id,
        completed_at_utc=completed_at_utc,
        artifact_hashes=artifact_hashes,
        metric_results=metric_results,
    )

    return result, run_id


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point.

    Returns the process exit code (0 on success).
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "uncertainty":
        return _run_uncertainty_cli(args)

    try:
        result, run_id = _run_cli_experiment(args)
    except Exception as exc:  # pragma: no cover - CLI boundary
        print(f"Experiment failed: {exc}", file=sys.stderr)
        return 1

    print(_format_result(result))
    print(f"\nRun ID: {run_id}")

    if not args.no_coupled:
        print(f"Artefacts written to: {args.output}")

    return 0


def _run_uncertainty_cli(args: argparse.Namespace) -> int:
    """Run the Monte Carlo uncertainty quantification CLI command.

    Creates one canonical :class:`ExperimentRunRecord` for the UQ run so the
    comparison group and individual trial results are durable and traceable.
    """
    import os
    import json

    run_id = f"run:cli:uncertainty:{uuid.uuid4()}"
    benchmark_id = "ieee-30-bus:wntr-net3"
    scenario_id = "power_water_cascade_uncertainty"
    config_hash = stable_hash(
        {
            "config": {
                "n_trials": args.samples,
                "master_seed": args.seed,
                "baseline_enabled": not args.no_baseline,
            },
            "inputs": {},
        }
    )
    code_revision = current_git_sha()
    started_at_utc = datetime.now(timezone.utc).isoformat()

    provenance = build_provenance(
        config={
            "n_trials": args.samples,
            "master_seed": args.seed,
            "baseline_enabled": not args.no_baseline,
        },
        inputs={},
        environment=None,
        rerun_command=(
            "python -m inframesh.experiments.power_water.cli uncertainty "
            f"--samples {args.samples} --seed {args.seed} "
            f"--output {args.output}"
            + (" --no-baseline" if args.no_baseline else "")
        ),
        entry_point="inframesh.experiments.power_water.cli:main",
    )

    record = build_run_record(
        run_id=run_id,
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        config_hash=config_hash,
        random_seed=args.seed,
        horizon_seconds=48 * 3600,
        macro_step_seconds=3600,
        scenario_hash=None,
        policy_id=None,
        code_revision=code_revision,
        working_tree_dirty=None,
        provenance=provenance,
        rerun_command=None,
        entry_point="inframesh.experiments.power_water.cli:main",
        started_at_utc=started_at_utc,
    )

    register_run(record)
    start_run(run_id)

    completed_at_utc: Optional[str] = None
    try:
        # Build baseline config for reference case.
        baseline = None
        if not args.no_baseline:
            baseline = ExperimentConfig(
                horizon_seconds=48 * 3600,
                outage_time_seconds=6 * 3600,
                repair_time_seconds=30 * 3600,
                seed=args.seed,
            )

        result = run_uncertainty_quantification(
            n_trials=args.samples,
            master_seed=args.seed,
            baseline_config=baseline,
        )
        completed_at_utc = datetime.now(timezone.utc).isoformat()
    except Exception as exc:  # pragma: no cover - CLI boundary
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        fail_run(
            run_id,
            completed_at_utc=completed_at_utc,
            failure_category="UncertaintyError",
            error_message=str(exc),
        )
        print(f"Uncertainty quantification failed: {exc}", file=sys.stderr)
        return 1

    print(_format_uncertainty_result(result))

    # Write artefacts.
    os.makedirs(args.output, exist_ok=True)
    report = {
        "config": {
            "n_trials": result.n_trials,
            "n_successful": result.n_successful,
            "n_failed": result.n_failed,
            "master_seed": result.master_seed,
        },
        "summary": {
            "mean_water_resilience": result.mean_water_resilience,
            "median_water_resilience": result.median_water_resilience,
            "std_water_resilience": result.std_water_resilience,
            "var_water_resilience": result.var_water_resilience,
            "se_water_resilience": result.se_water_resilience,
            "min_water_resilience": result.min_water_resilience,
            "max_water_resilience": result.max_water_resilience,
            "q5_water_resilience": result.q5_water_resilience,
            "q25_water_resilience": result.q25_water_resilience,
            "q75_water_resilience": result.q75_water_resilience,
            "q95_water_resilience": result.q95_water_resilience,
            "iqr_water_resilience": result.iqr_water_resilience,
            "ci_95_water_resilience": list(result.ci_95_water_resilience),
            "probability_below_0_5": result.probability_below_0_5,
            "probability_below_0_7": result.probability_below_0_7,
            "probability_below_0_9": result.probability_below_0_9,
            "ci_95_prob_below_0_5": list(result.ci_95_prob_below_0_5),
            "ci_95_prob_below_0_7": list(result.ci_95_prob_below_0_7),
            "ci_95_prob_below_0_9": list(result.ci_95_prob_below_0_9),
            "baseline_resilience": result.baseline_resilience,
            "baseline_mean_service": result.baseline_mean_service,
        },
        "uncertain_parameters": {
            name: {
                "unit": spec.unit,
                "baseline": spec.baseline,
                "min_value": spec.min_value,
                "max_value": spec.max_value,
                "distribution": spec.distribution,
                "provenance": spec.provenance,
                "meaning": spec.meaning,
            }
            for name, spec in UNCERTAIN_PARAMETERS.items()
        },
    }

    rerun_command = (
        "python -m inframesh.experiments.power_water.cli uncertainty "
        f"--samples {args.samples} --seed {args.seed} "
        f"--output {args.output}"
        + (" --no-baseline" if args.no_baseline else "")
    )
    provenance = build_provenance(
        config={
            "n_trials": args.samples,
            "master_seed": args.seed,
            "baseline_enabled": not args.no_baseline,
        },
        inputs={"uncertain_parameters": report["uncertain_parameters"]},
        environment=python_environment_snapshot(),
        rerun_command=rerun_command,
    )
    report["provenance"] = provenance

    with open(
        os.path.join(args.output, "uncertainty_report.json"), "w"
    ) as fh:
        json.dump(report, fh, indent=2)

    # Register artefact with canonical run record.
    try:
        register_artifact(
            run_id=run_id,
            logical_name="uncertainty_report.json",
            content=json.dumps(report, indent=2).encode("utf-8"),
            media_type="application/json",
            artifact_type="report",
            config_hash=config_hash,
            code_revision=code_revision,
            random_seed=args.seed,
            metric_version=None,
            source_pathway="cli",
            storage_root=args.output,
        )
    except ArtifactNotFoundError:
        pass  # Run may not exist during testing

    provenance = build_provenance(
        config={
            "n_trials": args.samples,
            "master_seed": args.seed,
            "baseline_enabled": not args.no_baseline,
        },
        inputs={"uncertain_parameters": report["uncertain_parameters"]},
        environment=python_environment_snapshot(),
        rerun_command=rerun_command,
    )
    report["provenance"] = provenance

    provenance_path = os.path.join(args.output, "provenance.json")
    provenance_content = json.dumps(provenance, indent=2).encode("utf-8")
    with open(provenance_path, "w", encoding="utf-8") as fh:
        fh.write(provenance_content.decode("utf-8"))

    try:
        register_artifact(
            run_id=run_id,
            logical_name="provenance.json",
            content=provenance_content,
            media_type="application/json",
            artifact_type="provenance",
            config_hash=config_hash,
            code_revision=code_revision,
            random_seed=args.seed,
            metric_version=None,
            source_pathway="cli",
            storage_root=args.output,
        )
    except ArtifactNotFoundError:
        pass

    artifact_hashes = compute_artifact_hashes(args.output)

    metric_results = {
        "n_trials": result.n_trials,
        "n_successful": result.n_successful,
        "n_failed": result.n_failed,
        "master_seed": result.master_seed,
        "mean_water_resilience": result.mean_water_resilience,
        "median_water_resilience": result.median_water_resilience,
        "std_water_resilience": result.std_water_resilience,
        "min_water_resilience": result.min_water_resilience,
        "max_water_resilience": result.max_water_resilience,
        "probability_below_0_5": result.probability_below_0_5,
        "probability_below_0_9": result.probability_below_0_9,
        "baseline_resilience": result.baseline_resilience,
        "baseline_mean_service": result.baseline_mean_service,
    }

    # Register dependency lock snapshot.
    for lock_name in ("requirements.lock", "requirements.txt"):
        lock_path = os.path.join(args.output, lock_name)
        if os.path.isfile(lock_path):
            with open(lock_path, "rb") as fh:
                lock_content = fh.read()
            try:
                register_artifact(
                    run_id=run_id,
                    logical_name=lock_name,
                    content=lock_content,
                    media_type="text/plain",
                    artifact_type="dependency_lock",
                    config_hash=config_hash,
                    code_revision=code_revision,
                    random_seed=args.seed,
                    metric_version=None,
                    source_pathway="cli",
                    storage_root=args.output,
                )
            except ArtifactNotFoundError:
                pass
            break

    complete_run(
        run_id,
        completed_at_utc=completed_at_utc,
        artifact_hashes=artifact_hashes,
        metric_results=metric_results,
    )

    write_provenance(args.output, provenance)
    write_dependency_lock_snapshot(args.output)

    print(f"\nArtefacts written to: {args.output}")
    print(f"\nRun ID: {run_id}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
