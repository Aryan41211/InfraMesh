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

from domain.asset import Asset, AssetDomain
from domain.dependency import Dependency
from domain.port import ServicePort
from domain.serialization import model_hash
from domain.topology import Topology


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
        # True only for adapters backed by a live solver network. The
        # coordinator steps only these adapters; synthetic builds and
        # mock adapters remain call-counted but are not advanced.
        self.supports_stepping: bool = False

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
        # Reset consumed-condition tracking for this step.
        self._consumed_condition_keys = set()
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

        This is a scalar summary of how well the adapter's domain is
        serving its demand at the last solved step. It is used by the
        coordinator to build a service history. Adapters that do not
        define a service level return None.
        """
        return None
