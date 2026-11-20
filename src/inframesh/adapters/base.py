"""Base adapter contract for all InfraMesh domain adapters.

Every domain adapter (power, water, transport) implements this interface.
The adapter translates a solver-native network into the canonical
``domain`` model (Asset, ServicePort, Dependency) and validates itself
before any coupling to the simulation coordinator (P3).

Design rules:
* Adapters expose stable canonical contracts, not solver-native objects.
* Adapter validation runs before coupling (P2 gate).
* Solver dependencies are optional imports; an adapter must report
  clearly when its solver is not installed.
* All adapter inputs/outputs are hash-addressed for reproducibility.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from inframesh.domain.asset import Asset, AssetDomain
from inframesh.domain.dependency import Dependency
from inframesh.domain.port import (
    AssetId,
    ConditionApplicationResult,
    ConditionLifecycleState,
    OperatingCondition,
    ServicePort,
)
from inframesh.domain.serialization import model_hash
from inframesh.domain.topology import Topology


class AdapterStatus(str, Enum):
    """Adapter lifecycle status."""

    NOT_READY = "not_ready"
    READY = "ready"
    VALIDATED = "validated"
    FAILED = "failed"


@dataclass
class AdapterResult:
    """Result of an adapter build/validate operation."""

    status: AdapterStatus
    assets: list[Asset] = field(default_factory=list)
    ports: list[ServicePort] = field(default_factory=list)
    dependencies: list[Dependency] = field(default_factory=list)
    topology: Optional[Topology] = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    config_hash: Optional[str] = None
    solver_version: Optional[str] = None
    solver_name: Optional[str] = None


class AdapterValidationError(Exception):
    """Raised when an adapter fails its own validation before coupling."""

    pass


class BaseAdapter:
    """Abstract base class for InfraMesh domain adapters.

    Subclasses must implement:
    * ``solver_name`` - human-readable solver name
    * ``build()`` - translate solver-native input to canonical model
    * ``validate()`` - run adapter self-validation (P2 gate)
    """

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        self.config = config or {}
        self.status = AdapterStatus.NOT_READY
        self._last_result: Optional[AdapterResult] = None
        self._operating_conditions: dict[Any, Any] = {}
        # Keys of operating conditions consumed during the last step.
        # Adapters that receive coupling conditions should update this set
        # so the coordinator can detect silent coupling failures where
        # conditions are passed but ignored.
        self._consumed_condition_keys: set[Any] = set()
        # Condition application results from the last step.
        # Adapters should record one result per condition received,
        # documenting whether it was validated, applied, and verified
        # against simulator state.
        self._applied_condition_results: list[ConditionApplicationResult] = []
        # True only for adapters backed by a live solver network. The
        # coordinator steps only these adapters; synthetic builds and
        # mock adapters remain call-counted but are not advanced.
        self.supports_stepping: bool = False
        # Simulation time and macro-step index of the current step.
        # Used by adapters when recording condition application results.
        self._simulation_time: float = 0.0
        self._timestep: int = 0
        # Checkpoint state for adapter state restoration.
        self.checkpoint_state: Optional[dict[str, Any]] = None

    @property
    def solver_name(self) -> str:
        """Human-readable solver name (e.g. "pandapower", "WNTR", "NetworkX")."""
        raise NotImplementedError

    @property
    def domain(self) -> AssetDomain:
        """Infrastructure domain this adapter serves."""
        raise NotImplementedError

    def build(self, solver_input: Any = None) -> AdapterResult:
        """Translate solver-native input into the canonical model.

        Args:
            solver_input: solver-native network object or path.

        Returns:
            AdapterResult with canonical assets, ports, dependencies,
            topology and validation status.
        """
        result = self._build_impl(solver_input)
        self.status = result.status
        self._last_result = result
        return result

    def _build_impl(self, solver_input: Any) -> AdapterResult:
        """Subclass implementation of build()."""
        raise NotImplementedError

    def validate(self) -> bool:
        """Run adapter self-validation before coupling (P2 gate).

        Returns True if the adapter passes self-validation.
        Raises AdapterValidationError if validation fails.
        """
        raise NotImplementedError

    def config_hash(self) -> Optional[str]:
        """Return the hash of the adapter configuration, or None."""
        if not self.config:
            return None
        return model_hash(self.config)

    def is_ready(self) -> bool:
        """True if the adapter has been built and validated."""
        return self.status in (AdapterStatus.READY, AdapterStatus.VALIDATED)

    def last_result(self) -> Optional[AdapterResult]:
        """Return the last build/validate result."""
        return self._last_result

    def apply_operating_conditions(
        self, conditions: Optional[dict[Any, Any]] = None
    ) -> None:
        """Accept boundary conditions from the coordinator.

        Coupled adapters receive typed operating conditions (for example,
        pump enabled/disabled states) before :meth:`step`. The default
        implementation stores the conditions without acting on them, so
        uncoupled adapters remain valid.

        Args:
            conditions: mapping of canonical consumer identifiers to the
                operating condition for the coming macro step.
        """
        self._operating_conditions = dict(conditions or {})
        # The base implementation stores conditions without acting on
        # them, so no keys are considered consumed. Subclasses that
        # act on conditions should update ``_consumed_condition_keys``.
        self._consumed_condition_keys = set()
        # Validate that each condition satisfies the OperatingCondition
        # protocol. Conditions that do not satisfy the protocol are
        # rejected.
        for key, condition in self._operating_conditions.items():
            if not isinstance(condition, OperatingCondition):
                self.record_condition_result(
                    condition_key=str(key),
                    condition_type="unknown",
                    lifecycle_state=ConditionLifecycleState.REJECTED,
                    failure_reason=(
                        "condition does not satisfy OperatingCondition "
                        f"protocol: {type(condition).__name__}"
                    ),
                    simulation_time=0.0,
                )

    @property
    def consumed_condition_keys(self) -> set[Any]:
        """Keys of operating conditions consumed during the last step.

        Adapters that receive coupling conditions should populate this set
        so the coordinator can detect silent coupling failures where
        conditions are passed but ignored. The default implementation
        reports no keys as consumed since the base implementation stores
        conditions without acting on them.
        """
        return set(self._consumed_condition_keys)

    @property
    def applied_condition_results(
        self,
    ) -> list[ConditionApplicationResult]:
        """Condition application results from the last step.

        Returns a list of :class:`ConditionApplicationResult` objects,
        one per condition received during the last :meth:`step` call.
        Each result documents whether the condition was validated,
        applied to simulator state, and verified against observed state.
        """
        return list(self._applied_condition_results)

    @property
    def simulation_time(self) -> float:
        """Simulation time of the current macro step, in seconds."""
        return self._simulation_time

    @property
    def timestep(self) -> int:
        """Macro-step index of the current step."""
        return self._timestep

    def record_condition_result(
        self,
        condition_key: str,
        condition_type: str,
        lifecycle_state: ConditionLifecycleState,
        expected_state: Any = None,
        actual_state: Any = None,
        source_asset_id: Optional[Any] = None,
        target_asset_id: Optional[Any] = None,
        failure_reason: Optional[str] = None,
        simulation_time: float = 0.0,
        timestep: int = 0,
    ) -> None:
        """Record the application result of one operating condition.

        Adapters should call this method for every condition they
        receive during a step, documenting the full lifecycle from
        validation through physical verification.

        Args:
            condition_key: canonical key identifying the condition.
            condition_type: human-readable condition type.
            lifecycle_state: lifecycle state after processing.
            expected_state: expected value after application.
            actual_state: actual value observed after verification.
            source_asset_id: asset that produced the condition.
            target_asset_id: asset the condition targets.
            failure_reason: reason if the condition was rejected,
                unsupported, unresolved, or failed application/
                verification.
            simulation_time: simulation time in seconds.
            timestep: macro-step index.
        """
        source_id = (
            source_asset_id.value
            if isinstance(source_asset_id, AssetId)
            else str(source_asset_id)
            if source_asset_id is not None
            else None
        )
        target_id = (
            target_asset_id.value
            if isinstance(target_asset_id, AssetId)
            else str(target_asset_id)
            if target_asset_id is not None
            else None
        )
        result = ConditionApplicationResult(
            condition_key=str(condition_key),
            source_asset_id=source_id,
            target_asset_id=target_id,
            condition_type=condition_type,
            expected_state=expected_state,
            actual_state=actual_state,
            lifecycle_state=lifecycle_state,
            failure_reason=failure_reason,
            simulation_time=float(simulation_time),
            timestep=int(timestep),
        )
        self._applied_condition_results.append(result)

    def step(
        self,
        simulation_time: float,
        macro_step_seconds: int,
        conditions: Optional[dict[Any, Any]] = None,
    ) -> Optional[AdapterResult]:
        """Advance the adapter by one macro step.

        The coordinator is the single simulation clock; adapters never
        advance time themselves. The default implementation is a no-op
        that returns the last result, preserving the behaviour of
        adapters that are not solver-backed.

        Args:
            simulation_time: start of the macro step in seconds.
            macro_step_seconds: macro-step duration in seconds.
            conditions: optional operating conditions for this step. When
                omitted, the conditions passed to
                :meth:`apply_operating_conditions` are used.

        Returns:
            The updated :class:`AdapterResult`, or None when the adapter
            has not been built.
        """
        # Reset consumed-condition and application-result tracking
        # for this step.
        self._consumed_condition_keys = set()
        self._applied_condition_results = []
        self._simulation_time = float(simulation_time)
        self._timestep = int(simulation_time / macro_step_seconds)
        if conditions is not None:
            self.apply_operating_conditions(conditions)
        return self._last_result

    def handle_event(self, event: Any) -> None:
        """Handle an exogenous or repair event targeted at this adapter.

        The default implementation ignores events. Solver-backed adapters
        override it to apply network state changes (for example, taking a
        line out of service).

        Args:
            event: a ``SimulationEvent`` dispatched by the coordinator.
        """
        return None

    def service_availability(self) -> Optional[float]:
        """Return the domain-level service availability in [0, 1].

        Computed as the mean availability across all service ports from the
        last adapter result. This is a direct derivation from recorded port
        data — never fabricated. Individual adapters may override for a more
        accurate domain-specific calculation (for example, weighting by
        nominal capacity or using solver-native service metrics).

        Returns None when the adapter has no result or no ports, so the
        coordinator records an empty service entry and the frontend can
        display an explicit unavailable-data state rather than a false
        zero-availability chart.
        """
        result = self.last_result()
        if result is None or not result.ports:
            return None
        return sum(p.availability for p in result.ports) / len(result.ports)

    def checkpoint(self) -> dict[str, Any]:
        """Create a serializable checkpoint of the adapter state.

        Captures adapter-specific state needed to resume stepping
        from this point. Subclasses that maintain solver state
        (tank levels, pump states, etc.) should override this to
        include that state. The checkpoint can be passed to
        :meth:`restore_from_checkpoint` to resume the simulation.

        Returns:
            A dictionary containing the serializable adapter state.
            The base implementation returns an empty dictionary.
        """
        return {}

    def restore_from_checkpoint(self, checkpoint: dict[str, Any]) -> None:
        """Restore adapter state from a checkpoint.

        Restores adapter-specific state captured by
        :meth:`checkpoint`. Subclasses that maintain solver state
        should override this to restore that state.

        Args:
            checkpoint: A checkpoint dictionary produced by
                :meth:`checkpoint`. The base implementation does
                nothing.
        """
        return None
