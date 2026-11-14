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


@dataclass(frozen=True)
class ConditionApplicationResult:
    """Result of applying one operating condition to an adapter.

    Records the full lifecycle of a condition from generation through
    physical verification. An adapter should produce one result per
    condition it receives during a macro step, so the coordinator can
    distinguish conditions that were merely acknowledged from conditions
    that actually changed simulator state.

    Attributes:
        condition_key: canonical key identifying the condition (e.g.
            consumer asset id or port id).
        source_asset_id: asset that produced the condition, if known.
        target_asset_id: asset the condition targets.
        condition_type: human-readable condition type (e.g.
            "pump_power_enabled").
        expected_state: expected value after application (e.g. True for
            enabled, False for disabled).
        actual_state: actual value observed after verification, or None
            if verification was not performed.
        lifecycle_state: current lifecycle state of the condition.
        failure_reason: machine-readable reason if the condition was
            rejected, unsupported, unresolved, or failed application/
            verification.
        simulation_time: simulation time at which the condition was
            applied, in seconds.
        timestep: macro-step index at which the condition was applied.
    """

    condition_key: str
    source_asset_id: Optional[str] = None
    target_asset_id: Optional[str] = None
    condition_type: str = ""
    expected_state: Any = None
    actual_state: Any = None
    lifecycle_state: ConditionLifecycleState = ConditionLifecycleState.RECEIVED
    failure_reason: Optional[str] = None
    simulation_time: float = 0.0
    timestep: int = 0

    def __post_init__(self) -> None:
        if not self.condition_key:
            raise ValueError("condition_key must be non-empty")
        if not self.condition_type:
            raise ValueError("condition_type must be non-empty")
        if self.simulation_time < 0.0:
            raise ValueError("simulation_time must be >= 0")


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

