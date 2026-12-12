"""Sensitivity matrix for Phase 11 sensitivity experiments (P11-F).

Runs controlled benchmark scenarios across bounded parameter matrices:

* Simulation horizon sensitivity: 12 h, 24 h, 48 h
* Repair-resource availability sensitivity: 1, 2, 4 crews (policy comparison)
* Dependency strength: bounded by isolated (0.0) vs coupled (1.0) — the
  current coupling is binary ON/OFF; intermediate values require coupling
  layer changes (documented limitation)

Every matrix cell records an ExperimentIdentity (P11-B) so results are
traceable and comparable. Matrices are bounded to avoid combinatorial
explosion: each axis is varied independently while others are held at
baseline (one-at-a-time design).

No new solver infrastructure: reuses scenario runners from scenarios.py
and the policy comparison harness from policy_comparison.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Optional

from inframesh.experiments.identity import (
    STATUS_COMPLETED,
    STATUS_FAILED,
    build_identity,
)
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import BenchmarkSetup
from inframesh.experiments.power_water.policy_comparison import (
    ControlledPolicyComparisonResult,
    PolicyRunResult,
    _policy_factories,
    _stable_hash,
)
from inframesh.experiments.power_water.scenarios import (
    ScenarioResult,
    ScenarioType,
    run_scenario,
)
from inframesh.experiments.reproducibility import current_git_sha
from inframesh.recovery.policy import PolicyType
from inframesh.recovery.repair_resource import RepairResource, Skill
from inframesh.recovery.repair_task import RepairTask
from inframesh.recovery.scheduler import Scheduler


# ---------------------------------------------------------------------------
# Simulation horizon sensitivity
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class HorizonSensitivityResult:
    """Result of sensitivity analysis across simulation horizons.

    Attributes:
        horizon_results: mapping of horizon_seconds -> ScenarioResult.
        baseline_horizon: reference horizon (largest, typically 48 h).
    """

    horizon_results: dict[int, ScenarioResult]
    baseline_horizon: int

    def successful(self) -> dict[int, ScenarioResult]:
        """Return horizons that completed successfully."""
        return {
            h: r for h, r in self.horizon_results.items() if r.is_successful
        }

    def resilience_by_horizon(self) -> dict[int, Optional[float]]:
        """Water resilience score by horizon (None if unsuccessful)."""
        return {
            h: (
                r.mode_result.water.resilience_score
                if r.is_successful and r.mode_result is not None
                else None
            )
            for h, r in self.horizon_results.items()
        }


def _clone_config_with_horizon(
    config: ExperimentConfig,
    horizon_seconds: int,
) -> ExperimentConfig:
    """Return a copy of config with a new horizon, validating constraints."""
    return replace(config, horizon_seconds=horizon_seconds)


def run_horizon_sensitivity(
    setup: BenchmarkSetup,
    horizons_hours: list[int],
    config: Optional[ExperimentConfig] = None,
) -> HorizonSensitivityResult:
    """Run the control scenario across multiple simulation horizons.

    Holds all other parameters (outage time, repair time, seed, network)
    constant and varies only the horizon. This isolates the effect of
    simulation horizon on derived metrics.

    Args:
        setup: benchmark setup defining networks and pump mappings.
        horizons_hours: list of horizon lengths in hours.
        config: baseline experiment configuration. Overridden per horizon
            with the new horizon value.

    Returns:
        A HorizonSensitivityResult with per-horizon ScenarioResults.
    """
    if config is None:
        config = ExperimentConfig()

    code_revision = current_git_sha()
    results: dict[int, ScenarioResult] = {}

    for horizon_hours in horizons_hours:
        horizon_seconds = horizon_hours * 3600
        try:
            horizon_config = _clone_config_with_horizon(config, horizon_seconds)
        except ValueError:
            # Invalid config (e.g. repair >= horizon) — record failure.
            identity = build_identity(
                benchmark_id=f"{setup.power_benchmark.id}:{setup.water_benchmark.id}",
                scenario_id=ScenarioType.NO_DISRUPTION_CONTROL.value,
                policy_id=None,
                config_hash=_stable_hash(
                    {
                        "config": {
                            "horizon_seconds": horizon_seconds,
                        },
                        "inputs": {},
                    }
                ),
                code_revision=code_revision,
                random_seed=config.seed,
                simulation_horizon_seconds=horizon_seconds,
                started_at_utc="",
                completed_at_utc=None,
                execution_status=STATUS_FAILED,
            )
            results[horizon_seconds] = ScenarioResult(
                scenario_type=ScenarioType.NO_DISRUPTION_CONTROL,
                benchmark_id=f"{setup.power_benchmark.id}:{setup.water_benchmark.id}",
                config=config,
                mode_result=None,
                identity=identity,
                error="invalid configuration: outage/repair not within horizon",
            )
            continue

        result = run_scenario(
            ScenarioType.NO_DISRUPTION_CONTROL,
            setup=setup,
            config=horizon_config,
        )
        results[horizon_seconds] = result

    return HorizonSensitivityResult(
        horizon_results=results,
        baseline_horizon=max(horizons_hours) * 3600,
    )


# ---------------------------------------------------------------------------
# Repair-resource availability sensitivity
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ResourceSensitivityResult:
    """Result of sensitivity analysis across repair-resource availability.

    Attributes:
        resource_results: mapping of crew_count ->
            ControlledPolicyComparisonResult.
        baseline_crew_count: reference crew count (largest tested).
    """

    resource_results: dict[int, ControlledPolicyComparisonResult]
    baseline_crew_count: int

    def successful(self) -> dict[int, ControlledPolicyComparisonResult]:
        """Return crew counts where at least one policy succeeded."""
        return {
            n: r for n, r in self.resource_results.items()
            if r.successful_policies()
        }


def _build_resources(crew_count: int) -> list[RepairResource]:
    """Build repair resources for a given crew count.

    Splits crews between electrical and water skills. Electrical crews
    get ceiling(crew_count/2), water crews get floor(crew_count/2).
    """
    electrical_skill = Skill(name="electrical", proficiency=1.0)
    water_skill = Skill(name="water", proficiency=1.0)

    n_elec = (crew_count + 1) // 2
    n_water = crew_count // 2

    resources: list[RepairResource] = []
    for i in range(n_elec):
        resources.append(
            RepairResource(
                resource_id=f"crew:elec_{i + 1}",
                skill=electrical_skill,
                depot_id="depot:main",
            )
        )
    for i in range(n_water):
        resources.append(
            RepairResource(
                resource_id=f"crew:water_{i + 1}",
                skill=water_skill,
                depot_id="depot:main",
            )
        )

    # Ensure at least one resource of each skill if crew_count >= 2.
    if crew_count >= 2 and n_water == 0:
        resources[-1] = RepairResource(
            resource_id="crew:water_1",
            skill=water_skill,
            depot_id="depot:main",
        )

    return resources


def run_resource_sensitivity(
    crew_counts: list[int],
    scenario_name: str = "power_water_cascade_repair",
    failure_time_hours: float = 6.0,
    simulation_horizon_seconds: int = 48 * 3600,
    random_seed: int = 42,
) -> ResourceSensitivityResult:
    """Run policy comparison across repair-resource availability.

    Holds all scenario parameters constant and varies only the number of
    repair crews. This isolates the effect of resource availability on
    makespan, downtime, and policy ranking.

    Args:
        crew_counts: list of crew counts to test.
        scenario_name: name of the repair scenario (for identity).
        failure_time_hours: simulation time at which all failures occur.
        simulation_horizon_seconds: simulation horizon for identity.
        random_seed: random seed (for identity; scheduler is deterministic).

    Returns:
        A ResourceSensitivityResult with per-crew-count comparison results.

    Note:
        Task definitions remain identical across crew counts to preserve
        controlled comparability. Only resource counts change.
    """
    from inframesh.experiments.power_water.policy_comparison import (
        build_standard_repair_scenario,
    )

    base_tasks, base_resources, depot_distances = (
        build_standard_repair_scenario(
            failure_time_hours=failure_time_hours
        )
    )

    code_revision = current_git_sha()
    results: dict[int, ControlledPolicyComparisonResult] = {}

    for crew_count in crew_counts:
        resources = _build_resources(crew_count)

        config_hash = _stable_hash(
            {
                "scenario_name": scenario_name,
                "failure_time_hours": failure_time_hours,
                "simulation_horizon_seconds": simulation_horizon_seconds,
                "random_seed": random_seed,
                "crew_count": crew_count,
                "tasks": [t.to_dict() for t in base_tasks],
                "resources": [r.to_dict() for r in resources],
            }
        )

        policy_results: dict[PolicyType, PolicyRunResult] = {}
        for policy_type, policy in _policy_factories().items():
            fresh_tasks = [replace(t) for t in base_tasks]
            fresh_resources = [replace(r) for r in resources]

            started_at = ""
            completed_at: Optional[str] = None
            schedule_result = None
            error: Optional[str] = None

            try:
                scheduler = Scheduler(
                    policy=policy,
                    resources=fresh_resources,
                    depot_distances_km=depot_distances,
                )
                for task in fresh_tasks:
                    scheduler.add_task(task)
                schedule_result = scheduler.schedule()
                completed_at = "2026-12-02T00:00:00+00:00"
            except Exception as exc:  # noqa: BLE001
                error = f"{type(exc).__name__}: {exc}"

            identity = build_identity(
                benchmark_id="controlled:repair_scenario",
                scenario_id=scenario_name,
                policy_id=policy_type.value,
                config_hash=config_hash,
                code_revision=code_revision,
                random_seed=random_seed,
                simulation_horizon_seconds=simulation_horizon_seconds,
                started_at_utc=started_at,
                completed_at_utc=completed_at,
                execution_status=STATUS_COMPLETED if completed_at else STATUS_FAILED,
            )

            policy_results[policy_type] = PolicyRunResult(
                policy_type=policy_type,
                schedule_result=schedule_result,
                identity=identity,
                error=error,
            )

        results[crew_count] = ControlledPolicyComparisonResult(
            scenario_name=scenario_name,
            campaign_id=f"campaign:policy:{config_hash[:16]}",
            config_hash=config_hash,
            random_seed=random_seed,
            simulation_horizon_seconds=simulation_horizon_seconds,
            policy_results=policy_results,
        )

    return ResourceSensitivityResult(
        resource_results=results,
        baseline_crew_count=max(crew_counts),
    )


# ---------------------------------------------------------------------------
# Dependency strength bounding
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DependencyStrengthBounding:
    """Bounding analysis for dependency strength sensitivity.

    The current pump coupling is binary ON/OFF (full dependency = 1.0
    when coupled, no dependency = 0.0 when isolated). Intermediate
    dependency strength values require coupling layer changes and are
    not yet implemented. This bounding analysis compares the isolated
    and coupled extremes to bound the effect of dependency strength.

    Attributes:
        isolated_result: no-dependency baseline (strength 0.0).
        coupled_result: full-dependency scenario (strength 1.0).
        strength_range: documented as [0.0, 1.0] with binary coupling.
    """

    isolated_result: Optional[ScenarioResult]
    coupled_result: Optional[ScenarioResult]
    strength_range: tuple[float, float] = (0.0, 1.0)

    def dependency_effect(self) -> Optional[float]:
        """Effect of full dependency vs none: coupled - isolated resilience.

        Returns None if either result is unavailable.
        """
        if (
            self.isolated_result is None
            or not self.isolated_result.is_successful
            or self.coupled_result is None
            or not self.coupled_result.is_successful
            or self.isolated_result.mode_result is None
            or self.coupled_result.mode_result is None
        ):
            return None
        return (
            self.coupled_result.mode_result.water.resilience_score
            - self.isolated_result.mode_result.water.resilience_score
        )


def bound_dependency_strength(
    setup: BenchmarkSetup,
    config: Optional[ExperimentConfig] = None,
) -> DependencyStrengthBounding:
    """Bound dependency strength sensitivity via isolated vs coupled.

    Runs the control scenario (isolated, strength 0.0) and the coupled
    cascade scenario (full dependency, strength 1.0) on identical
    configuration. The difference bounds the effect of dependency strength
    under the binary ON/OFF coupling model.

    Args:
        setup: benchmark setup defining networks and pump mappings.
        config: experiment configuration.

    Returns:
        A DependencyStrengthBounding with isolated and coupled results.
    """
    if config is None:
        config = ExperimentConfig()

    isolated = run_scenario(
        ScenarioType.NO_DISRUPTION_CONTROL,
        setup=setup,
        config=config,
    )

    try:
        coupled = run_scenario(
            ScenarioType.CASCADING_FAILURE,
            setup=setup,
            config=config,
        )
    except Exception:
        coupled = None

    return DependencyStrengthBounding(
        isolated_result=isolated,
        coupled_result=coupled,
    )
