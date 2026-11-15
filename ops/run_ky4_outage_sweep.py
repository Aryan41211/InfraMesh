"""Run the KY4 pump-outage duration sweep on a fixed 48 h horizon.

This is a targeted follow-up to the Phase 2 matrix. It does not re-run
the full matrix. It answers three questions the matrix alone cannot:

1. How long can the mapped KY4 pump stay closed before the demand-driven
   WNTR solve stops producing a complete end-of-step state?
2. Are the tank levels actually drawn down, or do they sit at their
   configured minimum because the adapter clamps the carried level?
3. Does the 12 h outage recover after repair, and does the 24 h outage
   fail before or after the repair step?

The sweep is water-side: the electrical network is represented by an
explicit pump-state schedule (pump closed at the configured outage time,
reopened at ``outage + duration``). That is the same schedule the
coordinator imposes on the water adapter for a direct pump outage, and
the artifact records separate equivalence checks against the coordinator
path together with coupled power-line-outage cases for the 12 h and 24 h
configurations.

The equivalence checks cover the longest completed outage duration (so a
successful trajectory can be compared) and the 12 h duration used by the
Phase 2 matrix. Each check records the structured failure of either path
and, when both paths fail, whether they stopped at the same macro step
with the same failure category. A coordinator failure is never reported
as agreement unless that parity is explicitly established.

Every run starts from a fresh adapter built by the benchmark setup, and
every macro step records solver evidence: row count, WNTR error code and
status, captured solver warnings, tank levels both as solved and as
carried, junction pressures, isolation counts, delivered/required
demand, and service availability. A step that does not produce a
complete converged result is recorded as a failure and stops that run;
no service value is invented for the unobserved remainder.

Usage (from the repository root, with ``src`` on ``PYTHONPATH``)::

    python ops/run_ky4_outage_sweep.py --out ky4_sweep.json

The same protocol can be run on another water benchmark as a control::

    python ops/run_ky4_outage_sweep.py --setup-id ieee30-net3 \
        --skip-coupled --skip-equivalence --out net3_sweep.json

The Net3 control uses the same outage durations and pump schedule, so a
boundary observed on KY4 can be compared with a network that does not
show one. The script is deterministic for fixed package versions and a
fixed benchmark. It takes tens of minutes because every step solves the
real WNTR network.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
from dataclasses import asdict, replace
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Optional

import networkx as nx
import numpy as np
import pandapower as pp
import scipy
import wntr

from inframesh.adapters.water import WaterAdapter
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import (
    get_benchmark_setup,
)
from inframesh.experiments.power_water.generic_runner import (
    FailureCategory,
    classify_run_failure,
    run_coupled_scenario,
)
from inframesh.simulation.event import EventType

SETUP_ID = "ieee30-ky4"
EXPERIMENT_ID = "ky4-outage-sweep-48h"

# The same protocol can be run on another water benchmark as a control.
# The Net3 control answers whether an observed KY4 boundary is specific
# to that network rather than a property of the outage protocol.
CONTROL_SETUP_ID = "ieee30-net3"
# Candidate outage durations for the first sweep. The list is a set of
# protocol choices, not an assumption that the transition lies inside it.
DEFAULT_DURATIONS_HOURS = (6, 9, 12, 15, 18, 21, 24)

OUTAGE_START_HOURS = 6
HORIZON_HOURS = 48
MACRO_STEP_SECONDS = 3600

# Configurations re-run through the coupled coordinator path so the
# matrix's 12 h and 24 h cases can be re-verified with complete-step
# validation active.
COUPLED_CASE_HOURS = (12, 24)

# The 12 h outage used by the Phase 2 matrix. It is always part of the
# equivalence comparison; the longest completed duration is added ahead
# of it so parity is also checked on a successful trajectory.
MATRIX_CASE_HOURS = 12


def _pump_event(event_type: str, pump_label: str) -> SimpleNamespace:
    """Build the minimal event shape the water adapter consumes."""
    return SimpleNamespace(
        event_type=SimpleNamespace(value=event_type),
        parameters={"element_type": "pump", "element_key": pump_label},
        event_id=f"sweep-{event_type}-{pump_label}",
    )


def _tank_configuration(adapter: WaterAdapter) -> list[dict[str, Any]]:
    """Return the configured tank geometry and levels for the artifact."""
    wn = adapter._template_wn
    if wn is None:  # pragma: no cover - defensive
        return []
    tanks: list[dict[str, Any]] = []
    for name in wn.tank_name_list:
        tank = wn.get_node(name)
        tanks.append(
            {
                "name": name,
                "elevation_m": round(float(tank.elevation), 6),
                "init_level_m": round(float(tank.init_level), 6),
                "min_level_m": round(float(tank.min_level), 6),
                "max_level_m": round(float(tank.max_level), 6),
                "diameter_m": round(float(tank.diameter), 6),
                "initial_headroom_above_min_m": round(
                    float(tank.init_level) - float(tank.min_level), 6
                ),
            }
        )
    return tanks


def _float_or_none(value: Any) -> Optional[float]:
    """Return a JSON-safe float (NaN/inf become None)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _step_record(
    adapter: WaterAdapter,
    simulation_time: float,
    macro_step_seconds: int,
    pump_label: str,
) -> dict[str, Any]:
    """Collect solver evidence from the step that just completed."""
    wn = adapter._last_wn
    results = adapter._last_results
    if wn is None or results is None:  # pragma: no cover - defensive
        raise RuntimeError("no solved state available for step record")

    junctions = list(wn.junction_name_list)
    demand = results.node["demand"]
    pressure = results.node["pressure"]
    head = results.node["head"]
    last = len(demand) - 1

    delivered = float(demand[junctions].iloc[last].sum())
    required = sum(
        float(
            wn.get_node(name).demand_timeseries_list.at(
                simulation_time + macro_step_seconds
            )
        )
        for name in junctions
    )

    tank_levels_solved: dict[str, Optional[float]] = {}
    for name in wn.tank_name_list:
        tank = wn.get_node(name)
        level = float(head[name].iloc[last]) - float(tank.elevation)
        tank_levels_solved[name] = round(level, 6)

    isolated = sum(
        1
        for name in junctions
        if getattr(wn.get_node(name), "_is_isolated", False)
    )

    pump_flow = None
    pump_status = None
    flowrate = results.link.get("flowrate")
    if flowrate is not None and pump_label in flowrate.columns:
        pump_flow = _float_or_none(flowrate[pump_label].iloc[last])
    status = results.link.get("status")
    if status is not None and pump_label in status.columns:
        pump_status = _float_or_none(status[pump_label].iloc[last])

    return {
        "simulation_time_seconds": float(simulation_time),
        "simulation_time_hours": round(
            float(simulation_time) / 3600.0, 6
        ),
        "solver_rows": int(len(demand)),
        "solver_error_code": getattr(results, "error_code", None),
        "solver_warnings": list(adapter.last_solver_warnings),
        "pump_enabled": bool(adapter._link_enabled(pump_label)),
        "pump_flow_m3s": pump_flow,
        "pump_solver_status": pump_status,
        "tank_levels_solved_m": tank_levels_solved,
        "tank_levels_carried_m": {
            name: round(float(level), 6)
            for name, level in adapter._tank_levels.items()
        },
        "min_junction_pressure_m": _float_or_none(
            pressure[junctions].iloc[last].min()
        ),
        "junctions_below_required_pressure": int(
            (
                pressure[junctions].iloc[last]
                < float(adapter.config.required_pressure_m)
            ).sum()
        ),
        "isolated_junctions": int(isolated),
        "delivered_demand_m3s": round(delivered, 9),
        "required_demand_m3s": round(required, 9),
        "service_availability": _float_or_none(
            adapter.service_availability()
        ),
    }


def _run_one(
    setup,
    config: ExperimentConfig,
    duration_hours: int,
    pump_label: str,
    repetition: int = 1,
    experiment_id: str = EXPERIMENT_ID,
) -> dict[str, Any]:
    """Run one direct pump-outage configuration on a fresh adapter."""
    outage_start = OUTAGE_START_HOURS * 3600
    repair = outage_start + duration_hours * 3600
    run_config = replace(
        config,
        outage_time_seconds=float(outage_start),
        repair_time_seconds=float(repair),
    )
    adapter = setup.build_water(run_config)
    steps: list[dict[str, Any]] = []
    failure: Optional[dict[str, Any]] = None
    last_valid: Optional[float] = None

    for step_index in range(
        int(run_config.horizon_seconds // MACRO_STEP_SECONDS)
    ):
        t = float(step_index * MACRO_STEP_SECONDS)
        if abs(t - outage_start) < 1e-9:
            adapter.handle_event(_pump_event("water_disruption", pump_label))
        if abs(t - repair) < 1e-9:
            adapter.handle_event(_pump_event("repair_complete", pump_label))
        try:
            adapter.step(t, MACRO_STEP_SECONDS)
        except Exception as error:  # noqa: BLE001 - recorded as evidence
            failure = {
                "failed_at_seconds": t,
                "failed_at_hours": round(t / 3600.0, 6),
                "last_valid_seconds": last_valid,
                "error_type": type(error).__name__,
                "error": str(error),
                "category": classify_run_failure(error).value,
                "solver_warnings": list(adapter.last_solver_warnings),
            }
            break
        record = _step_record(adapter, t, MACRO_STEP_SECONDS, pump_label)
        steps.append(record)
        last_valid = float(t + MACRO_STEP_SECONDS)

    service_values = [
        record["service_availability"]
        for record in steps
        if record["service_availability"] is not None
    ]
    pressures = [
        record["min_junction_pressure_m"]
        for record in steps
        if record["min_junction_pressure_m"] is not None
    ]
    solved_tank_levels = {
        name: [
            record["tank_levels_solved_m"][name]
            for record in steps
            if record["tank_levels_solved_m"].get(name) is not None
        ]
        for name in (steps[0]["tank_levels_solved_m"] if steps else {})
    }

    return {
        "experiment_id": f"{experiment_id}-{duration_hours}h-r{repetition}",
        "repetition": repetition,
        "outage_start_seconds": float(outage_start),
        "repair_time_seconds": float(repair),
        "outage_duration_hours": duration_hours,
        "config": asdict(run_config),
        "status": "failed" if failure else "completed",
        "failure": failure,
        "steps_solved": len(steps),
        "last_valid_seconds": last_valid,
        "unobserved_seconds": (
            None
            if last_valid is None
            else float(run_config.horizon_seconds) - float(last_valid)
        ),
        "min_service_observed": min(service_values) if service_values else None,
        "final_service": service_values[-1] if service_values else None,
        "min_junction_pressure_observed_m": (
            min(pressures) if pressures else None
        ),
        "service_after_repair": (
            [
                {
                    "hour": record["simulation_time_hours"],
                    "service": record["service_availability"],
                }
                for record in steps
                if record["simulation_time_seconds"] >= repair
            ]
            if failure is None or repair <= (last_valid or 0.0)
            else []
        ),
        "tank_level_series_m": solved_tank_levels,
        "min_tank_levels_solved_m": {
            name: (min(values) if values else None)
            for name, values in solved_tank_levels.items()
        },
        "steps": steps,
    }


def _summarize_sweep(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Describe the transition interval supported by the executed runs."""
    feasible = [run for run in runs if run["status"] == "completed"]
    infeasible = [run for run in runs if run["status"] == "failed"]
    longest_feasible = max(
        (run["outage_duration_hours"] for run in feasible), default=None
    )
    shortest_infeasible = min(
        (run["outage_duration_hours"] for run in infeasible), default=None
    )
    transition_supported = (
        longest_feasible is not None
        and shortest_infeasible is not None
        and longest_feasible < shortest_infeasible
    )
    return {
        "durations_tested_hours": sorted(
            run["outage_duration_hours"] for run in runs
        ),
        "completed_durations_hours": sorted(
            run["outage_duration_hours"] for run in feasible
        ),
        "failed_durations_hours": sorted(
            run["outage_duration_hours"] for run in infeasible
        ),
        "longest_feasible_outage_hours": longest_feasible,
        "shortest_infeasible_outage_hours": shortest_infeasible,
        "transition_interval_supported": transition_supported,
        "interpretation_limit": (
            "Model- and configuration-specific hydraulic feasibility "
            "boundary for this KY4 benchmark, PDD formulation, pump "
            "schedule, initial tank state and solver settings. Not a "
            "universal water-system threshold and not a validated "
            "operating limit."
        ),
    }


def _repeat_boundary_runs(
    setup,
    config: ExperimentConfig,
    pump_label: str,
    runs: list[dict[str, Any]],
    durations: list[int],
    experiment_id: str = EXPERIMENT_ID,
) -> list[dict[str, Any]]:
    """Re-run boundary durations on fresh adapters and compare outcomes.

    The first execution of each duration is taken from the sweep; one
    independent repetition is executed so the comparison does not double
    the sweep cost.
    """
    repetitions: list[dict[str, Any]] = []
    for hours in durations:
        reference = next(
            run for run in runs if run["outage_duration_hours"] == hours
        )
        repeat = _run_one(
            setup,
            config,
            hours,
            pump_label,
            repetition=2,
            experiment_id=experiment_id,
        )
        reference_services = [
            step["service_availability"] for step in reference["steps"]
        ]
        repeat_services = [
            step["service_availability"] for step in repeat["steps"]
        ]
        deltas = [
            abs((a or 0.0) - (b or 0.0))
            for a, b in zip(reference_services, repeat_services)
        ]
        repetitions.append(
            {
                "outage_duration_hours": hours,
                "first_status": reference["status"],
                "second_status": repeat["status"],
                "same_outcome": reference["status"] == repeat["status"],
                "steps_first": reference["steps_solved"],
                "steps_second": repeat["steps_solved"],
                "max_abs_service_delta": max(deltas) if deltas else None,
                "numeric_variation_note": (
                    "The solver is deterministic for a fixed configuration; "
                    "identical outcomes indicate reproducibility, not a "
                    "stochastic uncertainty estimate."
                ),
            }
        )
    return repetitions


def _coupled_case(
    setup,
    base_config: ExperimentConfig,
    duration_hours: int,
    pump_label: str,
    experiment_id: str = EXPERIMENT_ID,
) -> dict[str, Any]:
    """Run the coupled power-line-outage case for a given outage duration."""
    config = replace(
        base_config,
        repair_time_seconds=(
            OUTAGE_START_HOURS + duration_hours
        ) * 3600,
    )
    record: dict[str, Any] = {
        "experiment_id": f"{experiment_id}-coupled-{duration_hours}h",
        "outage_duration_hours": duration_hours,
        "config": asdict(config),
        "kind": "coupled_power_line_outage",
    }
    try:
        result = run_coupled_scenario(setup, config, line_outage=True)
    except Exception as error:  # noqa: BLE001 - recorded as evidence
        failure = getattr(error, "failure", None)
        record.update(
            {
                "status": "failed",
                "failure_category": (
                    failure.category.value
                    if failure is not None
                    else classify_run_failure(error).value
                ),
                "error_type": type(error).__name__,
                "error": str(error),
                "failure": failure.to_dict() if failure is not None else None,
                "metrics": None,
            }
        )
        return record

    record.update(
        {
            "status": "completed",
            "failure_category": FailureCategory.SUCCESS.value,
            "failure": None,
            "metrics": {
                "water": asdict(result.water),
                "power": asdict(result.power),
                "events_processed": result.events_processed,
                "manifest_hash": result.manifest_hash,
            },
        }
    )
    return record


def _equivalence_check(
    setup,
    base_config: ExperimentConfig,
    duration_hours: int,
    pump_label: str,
    reference_run: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Compare the direct water sweep with the coordinator path.

    Both paths run the same pump schedule with the power-line outage
    disabled, so the pump state is the only intended difference. The
    comparison is on water metrics, not on a full trajectory. The direct
    run is reused from the sweep when the same duration is available.

    Either path may stop before the horizon. A coordinator failure is
    reported as failure evidence, and agreement is only claimed when both
    paths stop at the same macro step with the same failure category.
    """
    config = replace(
        base_config,
        repair_time_seconds=(
            OUTAGE_START_HOURS + duration_hours
        ) * 3600,
    )
    repair = config.repair_time_seconds
    events = [
        (
            OUTAGE_START_HOURS * 3600,
            EventType.WATER_DISRUPTION,
            "water",
            {"element_type": "pump", "element_key": pump_label},
        ),
        (
            repair,
            EventType.REPAIR_COMPLETE,
            "water",
            {"element_type": "pump", "element_key": pump_label},
        ),
    ]
    direct = reference_run or _run_one(
        setup, config, duration_hours, pump_label
    )
    direct_failure = direct["failure"]
    try:
        coordinated = run_coupled_scenario(
            setup, config, extra_events=events, line_outage=False
        )
    except Exception as error:  # noqa: BLE001 - recorded as evidence
        failure = getattr(error, "failure", None)
        record: dict[str, Any] = {
            "outage_duration_hours": duration_hours,
            "status": "coordinator_failed",
            "direct_status": direct["status"],
            "error_type": type(error).__name__,
            "error": str(error),
            "coordinator_failure_category": (
                failure.category.value
                if failure is not None
                else classify_run_failure(error).value
            ),
            "coordinator_failure": (
                failure.to_dict() if failure is not None else None
            ),
            "direct_failure": direct_failure,
        }
        if direct_failure is not None and failure is not None:
            same_step = (
                direct_failure.get("failed_at_seconds") is not None
                and failure.failed_at_seconds is not None
                and abs(
                    float(direct_failure["failed_at_seconds"])
                    - float(failure.failed_at_seconds)
                )
                < 1e-6
            )
            record["same_failure_step"] = same_step
            record["same_failure_category"] = (
                direct_failure.get("category") == failure.category.value
            )
            if same_step:
                record["status"] = "both_failed"
        return record

    direct_services = [
        step["service_availability"] for step in direct["steps"]
    ]
    coordinated_curve = [
        point.availability for point in coordinated.water_curve.points[1:]
    ]
    deltas = [
        abs((a or 0.0) - b)
        for a, b in zip(direct_services, coordinated_curve)
    ]
    return {
        "outage_duration_hours": duration_hours,
        "status": (
            "compared" if direct["status"] == "completed" else "divergent"
        ),
        "direct_status": direct["status"],
        "coordinated_status": "completed",
        "direct_steps": direct["steps_solved"],
        "coordinated_samples": len(coordinated_curve),
        "max_abs_service_delta": max(deltas) if deltas else None,
        "direct_final_service": direct["final_service"],
        "coordinated_min_service": coordinated.water.min_availability,
        "direct_failure": direct_failure,
        "coordinator_failure": None,
        "note": (
            "Both paths use the same pump schedule with the power-line "
            "outage disabled. The direct path labels each sample by the "
            "macro-step start time, while the coordinator records service "
            "at the end of each macro step, so the comparison is "
            "element-wise over the step sequence rather than timestamp-"
            "aligned."
        ),
    }


def _experiment_id_for(setup_id: str) -> str:
    """Derive a sweep experiment ID from the benchmark setup ID."""
    short = setup_id
    for prefix in ("ieee14-", "ieee30-", "ieee118-"):
        if short.startswith(prefix):
            short = short[len(prefix) :]
            break
    return f"{short}-outage-sweep-48h"


def _versions() -> dict[str, str]:
    """Return the solver and package versions that produced the artifact."""
    return {
        "python": platform.python_version(),
        "pandapower": pp.__version__,
        "wntr": wntr.__version__,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "networkx": nx.__version__,
    }


def build_artifact(
    durations_hours: tuple[int, ...],
    include_coupled: bool = True,
    include_equivalence: bool = True,
    setup_id: str = SETUP_ID,
) -> dict[str, Any]:
    """Run the sweep and return the JSON-serialisable artifact."""
    experiment_id = _experiment_id_for(setup_id)
    setup = get_benchmark_setup(setup_id)
    base_config = ExperimentConfig(
        horizon_seconds=HORIZON_HOURS * 3600,
        macro_step_seconds=MACRO_STEP_SECONDS,
        outage_time_seconds=OUTAGE_START_HOURS * 3600,
        repair_time_seconds=(
            OUTAGE_START_HOURS + durations_hours[0]
        ) * 3600,
        seed=42,
    )
    pump_label = setup.pump_mappings[0].pump_label

    probe = setup.build_water(base_config)
    tanks = _tank_configuration(probe)
    water_topology = {
        "junctions": len(probe._template_wn.junction_name_list),
        "reservoirs": len(probe._template_wn.reservoir_name_list),
        "tanks": len(probe._template_wn.tank_name_list),
        "pipes": len(probe._template_wn.pipe_name_list),
        "pumps": len(probe._template_wn.pump_name_list),
        "valves": len(probe._template_wn.valve_name_list),
        "demand_model": probe.config.demand_model,
        "required_pressure_m": probe.config.required_pressure_m,
        "minimum_pressure_m": probe.config.minimum_pressure_m,
        "pressure_exponent": probe.config.pressure_exponent,
        "macro_step_seconds": probe.config.macro_step_seconds,
    }

    runs: list[dict[str, Any]] = []
    for hours in durations_hours:
        print(f"[sweep] {setup_id} outage {hours} h", flush=True)
        runs.append(
            _run_one(
                setup,
                base_config,
                hours,
                pump_label,
                experiment_id=experiment_id,
            )
        )

    summary = _summarize_sweep(runs)
    boundary_durations = [
        hours
        for hours in (
            summary["longest_feasible_outage_hours"],
            summary["shortest_infeasible_outage_hours"],
        )
        if hours is not None
    ]
    repetitions = _repeat_boundary_runs(
        setup,
        base_config,
        pump_label,
        runs,
        boundary_durations,
        experiment_id=experiment_id,
    )

    coupled_cases: list[dict[str, Any]] = []
    if include_coupled:
        for hours in COUPLED_CASE_HOURS:
            print(f"[coupled] outage {hours} h", flush=True)
            coupled_cases.append(
                _coupled_case(
                    setup,
                    base_config,
                    hours,
                    pump_label,
                    experiment_id=experiment_id,
                )
            )

    equivalence_checks: list[dict[str, Any]] = []
    if include_equivalence:
        equivalence_durations: list[int] = []
        longest = summary["longest_feasible_outage_hours"]
        if longest is not None:
            equivalence_durations.append(int(longest))
        if MATRIX_CASE_HOURS not in equivalence_durations:
            equivalence_durations.append(MATRIX_CASE_HOURS)
        for hours in equivalence_durations:
            print(
                f"[equivalence] direct vs coordinator, {hours} h",
                flush=True,
            )
            reference = next(
                (
                    run
                    for run in runs
                    if run["outage_duration_hours"] == hours
                ),
                None,
            )
            equivalence_checks.append(
                _equivalence_check(
                    setup,
                    base_config,
                    hours,
                    pump_label,
                    reference_run=reference,
                )
            )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "phase": "research-validation-phase-2",
        "experiment_id": experiment_id,
        "setup_id": setup_id,
        "water_benchmark": asdict(setup.water_benchmark),
        "pump_label": pump_label,
        "tank_configuration": tanks,
        "water_topology": water_topology,
        "timing": {
            "horizon_hours": HORIZON_HOURS,
            "macro_step_seconds": MACRO_STEP_SECONDS,
            "outage_start_hours": OUTAGE_START_HOURS,
            "candidate_durations_hours": list(durations_hours),
            "repair_policy": (
                "pump reopened at outage_start + outage duration"
            ),
        },
        "packages": _versions(),
        "duration_sweep": runs,
        "summary": summary,
        "repetitions": repetitions,
        "coupled_cases": coupled_cases,
        "equivalence_checks": equivalence_checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        required=True,
        help="Path of the JSON artifact to write.",
    )
    parser.add_argument(
        "--durations",
        default=",".join(str(item) for item in DEFAULT_DURATIONS_HOURS),
        help="Comma-separated outage durations in hours.",
    )
    parser.add_argument(
        "--setup-id",
        default=SETUP_ID,
        help=(
            "Benchmark setup to sweep "
            f"(default {SETUP_ID}; use {CONTROL_SETUP_ID} as a control)."
        ),
    )
    parser.add_argument(
        "--skip-coupled",
        action="store_true",
        help="Skip the coupled 12 h/24 h coordinator cases.",
    )
    parser.add_argument(
        "--skip-equivalence",
        action="store_true",
        help="Skip the direct-vs-coordinator equivalence check.",
    )
    args = parser.parse_args(argv)

    durations = tuple(
        int(item) for item in args.durations.split(",") if item.strip()
    )
    artifact = build_artifact(
        durations,
        include_coupled=not args.skip_coupled,
        include_equivalence=not args.skip_equivalence,
        setup_id=args.setup_id,
    )
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(artifact, handle, indent=2)
        handle.write("\n")
    print(f"wrote {args.out}", flush=True)
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    raise SystemExit(main())
