"""Typed service interfaces (service ports).

Design rules (architecture/data_model.md; cosimulation_design.md §5):

* A port belongs to exactly one asset and has a direction
  (provides/consumes), service type, unit, capacity, availability and
  temporal semantics.
* A single asset may provide and/or consume multiple services; no asset
  is assumed to provide only one service.
* Quantitative values declare units; dimensional compatibility is
  enforced (units.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional, Protocol, runtime_checkable

from .ids import AssetId, PortId
from .provenance import Provenance
from .units import Quantity, Unit


class ConditionLifecycleState(str, Enum):
    """Lifecycle state of an operating condition as it moves through the
    adapter pipeline.

    GENERATED: condition created by the coordinator/coupling.
    RECEIVED: adapter has accepted the condition into its condition store.
    VALIDATED: adapter has validated the condition targets a known asset.
    APPLIED: condition has been translated into simulator state changes.
    VERIFIED: adapter has confirmed the simulator state reflects the
        condition.
    REJECTED: condition was invalid and not applied.
    UNSUPPORTED: adapter does not support this condition type.
    UNRESOLVED: condition targets an unknown asset or port.
    APPLICATION_FAILED: adapter attempted to apply but the simulator
        rejected or could not represent it.
    VERIFICATION_FAILED: condition was applied but verification against
        simulator state failed.
    SOLVER_FAILED: the hydraulic solver did not complete successfully for
        the step in which the condition was applied, so solver-result
        verification could not be performed.
    RESULT_UNAVAILABLE: the solver completed but the required solver
        output (for example pump status) is missing for the target asset,
        so verification cannot be concluded.
    """

    GENERATED = "generated"
    RECEIVED = "received"
    VALIDATED = "validated"
    APPLIED = "applied"
    VERIFIED = "verified"
    REJECTED = "rejected"
    UNSUPPORTED = "unsupported"
    UNRESOLVED = "unresolved"
    APPLICATION_FAILED = "application_failed"
    VERIFICATION_FAILED = "verification_failed"
    SOLVER_FAILED = "solver_failed"
    RESULT_UNAVAILABLE = "result_unavailable"


class CouplingStatus(str, Enum):
    """Outcome of a dependency or pump-coupling evaluation.

    These states are deliberately distinct from
    :class:`ConditionLifecycleState`: they describe whether a coupling was
    configured, disabled, blocked by a missing supplier port, legitimately
    blocked by an unavailable port, or successfully applied to a consumer.
    A missing supplier port is never reported as a healthy availability.
    """

    NOT_CONFIGURED = "not_configured"
    EXPLICITLY_DISABLED = "explicitly_disabled"
    SUPPLIER_MISSING = "supplier_missing"
    PORT_UNAVAILABLE = "port_unavailable"
    SUCCESSFULLY_APPLIED = "successfully_applied"


@dataclass(frozen=True)
class ConditionApplicationResult:
    """Result of applying one operating condition to an adapter.

    Records the full lifecycle of a condition from generation through
    physical verification. An adapter should produce one result per
    condition it receives during a macro step, so the coordinator can
    distinguish conditions that were merely acknowledged from conditions
    that actually changed simulator state.

    Verification levels (``verification_level``):

    * 0 - received: condition was accepted into the adapter store.
    * 1 - validated: condition satisfies the operating-condition contract.
    * 2 - applied: condition was translated into simulator configuration.
    * 3 - configuration_verified: configured initial state matches the
      expected state (model configuration, not solver output).
    * 4 - solver_verified: time-indexed solver output matches the expected
      operating state (genuine solver-result verification).
    * 5 - effect_verified: physical effect assessed against hydraulic
      outputs (pump flow, head, node pressure, service).

    A condition must never report a higher level than was actually
    achieved: for example, level 4 requires the solver to have executed
    and produced the required output; a missing solver result cannot be
    treated as successful verification.

    Attributes:
        condition_key: canonical key identifying the condition (e.g.
            consumer asset id or port id).
        source_asset_id: asset that produced the condition, if known.
        target_asset_id: asset the condition targets.
        condition_type: human-readable condition type (e.g.
            "pump_power_enabled").
        expected_state: expected value after application (e.g. True for
            enabled, False for disabled).
        configuration_state: actual value written into the simulator
            configuration (e.g. link initial_status), or None if not
            applied.
        solver_state: actual value reported by the solver (e.g.
            time-indexed link status), or None if unavailable.
        actual_state: authoritative observed state after verification;
            aliases ``solver_state`` when solver-verified, otherwise
            ``configuration_state``.
        lifecycle_state: current lifecycle state of the condition.
        verification_level: deepest verification level achieved (0-5).
        failure_reason: machine-readable reason if the condition was
            rejected, unsupported, unresolved, or failed application/
            verification.
        solver_executed: True if the hydraulic solver ran for the step in
            which this condition was applied.
        solver_error_code: WNTR result status code, or None when the solver
            did not run. WNTR leaves this unset on success; ``0`` means
            ``ResultsStatus.error`` and must never be read as success.
        effect_verified: True if a physical effect was assessed for this
            condition.
        effect_measure: hydraulic measurements used for the physical-effect
            assessment (e.g. pump flow, head, node pressure), or None.
        simulation_time: simulation time at which the condition was
            applied, in seconds.
        timestep: macro-step index at which the condition was applied.
    """

    condition_key: str
    source_asset_id: Optional[str] = None
    target_asset_id: Optional[str] = None
    condition_type: str = ""
    expected_state: Any = None
    configuration_state: Any = None
    solver_state: Any = None
    actual_state: Any = None
    lifecycle_state: ConditionLifecycleState = ConditionLifecycleState.RECEIVED
    verification_level: int = 0
    failure_reason: Optional[str] = None
    solver_executed: bool = False
    solver_error_code: Optional[int] = None
    effect_verified: bool = False
    effect_measure: Optional[dict[str, Any]] = None
    simulation_time: float = 0.0
    timestep: int = 0

    def __post_init__(self) -> None:
        if not self.condition_key:
            raise ValueError("condition_key must be non-empty")
        if not self.condition_type:
            raise ValueError("condition_type must be non-empty")
        if self.simulation_time < 0.0:
            raise ValueError("simulation_time must be >= 0")
        if not 0 <= self.verification_level <= 5:
            raise ValueError("verification_level must be in [0, 5]")


class PortDirection(str, Enum):  # type: ignore[misc]
    PROVIDES = "provides"
    CONSUMES = "consumes"


@dataclass(frozen=True)
class ServicePort:
    """Typed service interface exposed/consumed by an asset.

    ``availability`` is a dimensionless fraction in [0, 1] representing
    the share of nominal capacity currently available (1.0 = fully
    available). ``nominal`` and ``capacity`` are optional Quantities.
    """

    port_id: PortId
    asset_id: AssetId
    direction: PortDirection
    service_type: str  # e.g. "power", "water_flow", "pressure", "accessibility"
    unit: Unit
    nominal: Optional[Quantity] = None
    capacity: Optional[Quantity] = None
    availability: float = 1.0
    temporal_support: str = "instantaneous"
    provenance: Provenance = Provenance.ASSUMED

    def __post_init__(self) -> None:
        if not self.service_type or not self.service_type.strip():
            raise ValueError("service_type must be non-empty")
        if self.nominal is not None and not self.nominal.unit.is_compatible_with(
            self.unit
        ):
            raise ValueError(
                f"nominal unit {self.nominal.unit.symbol} is incompatible "
                f"with port unit {self.unit.symbol}"
            )
        if self.capacity is not None and not self.capacity.unit.is_compatible_with(
            self.unit
        ):
            raise ValueError(
                f"capacity unit {self.capacity.unit.symbol} is incompatible "
                f"with port unit {self.unit.symbol}"
            )
        if not 0.0 <= self.availability <= 1.0:
            raise ValueError("availability must be in [0, 1]")
        allowed = {"instantaneous", "interval_average", "interval_total"}
        if self.temporal_support not in allowed:
            raise ValueError(
                f"temporal_support must be one of {sorted(allowed)}, "
                f"got {self.temporal_support!r}"
            )

    @property
    def available_quantity(self) -> Optional[Quantity]:
        """Nominal capacity scaled by availability, or None if nominal unset."""
        if self.nominal is None:
            return None
        return Quantity(
            value=self.nominal.value * self.availability,
            unit=self.nominal.unit,
            temporal_support=self.nominal.temporal_support,
        )


@runtime_checkable
class OperatingCondition(Protocol):
    """Typed protocol for boundary operating conditions passed from the
    coordinator to coupled adapters.

    A coupling decision (for example, :class:`coupling.PumpPowerDecision`)
    must satisfy this protocol so that adapters can consume it without
    relying on duck typing alone.

    The canonical implementation is :class:`coupling.PumpPowerDecision`,
    which exposes ``enabled`` (bool) and ``reason`` (str).

    Adapters that receive operating conditions should verify that each
    condition satisfies this protocol before acting on it, and should
    record which conditions were consumed so the coordinator can detect
    silent coupling failures.
    """

    @property
    def enabled(self) -> bool:
        """Whether the condition enables the target to operate."""
        ...

    @property
    def reason(self) -> str:
        """Machine-readable reason for the enable/disable decision."""
        ...

