"""Explicit lifecycle for pump link overrides in the water adapter.

Scenario disruptions and repairs must not be pinned into the WNTR template
forever. This module records who owns a pump's state, when that ownership
expires, and when coupling must be re-evaluated. It is a state machine only;
the coordinator remains the single event scheduler.

Precedence (highest first): repair, disruption, configured forced status,
derived coupling, template default. A repair clears the disruption it
replaces and lasts one macro step by default, after which coupling decides
the pump state again.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

EXPIRY_TOLERANCE_SECONDS = 1e-9


class PumpOverrideSource(str, Enum):
    """Owner of a pump link state override."""

    REPAIR = "repair_complete"
    DISRUPTION = "water_disruption"
    CONFIG = "forced_link_status"
    COUPLING = "coupling_decision"
    TEMPLATE = "template_default"


_SOURCE_PRECEDENCE = {
    PumpOverrideSource.REPAIR: 40,
    PumpOverrideSource.DISRUPTION: 30,
    PumpOverrideSource.CONFIG: 20,
    PumpOverrideSource.COUPLING: 10,
    PumpOverrideSource.TEMPLATE: 0,
}


@dataclass(frozen=True)
class PumpOverride:
    """One explicit, provenance-bearing pump state override."""

    link_name: str
    enabled: bool
    source: PumpOverrideSource
    simulation_time: float
    event_id: Optional[str] = None
    reason: Optional[str] = None
    expires_at_seconds: Optional[float] = None
    provenance: str = "scenario_event"

    def __post_init__(self) -> None:
        if not self.link_name:
            raise ValueError("link_name must be non-empty")
        if not isinstance(self.enabled, bool):
            raise ValueError("pump override enabled must be a boolean")
        if not math.isfinite(float(self.simulation_time)):
            raise ValueError("simulation_time must be finite")
        if float(self.simulation_time) < 0.0:
            raise ValueError("simulation_time must be non-negative")
        if self.expires_at_seconds is not None:
            expiry = float(self.expires_at_seconds)
            if not math.isfinite(expiry) or expiry < float(self.simulation_time):
                raise ValueError("expires_at_seconds must be finite and not in the past")

    @property
    def precedence(self) -> int:
        return _SOURCE_PRECEDENCE[self.source]

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible checkpoint record."""
        return {
            "link_name": self.link_name,
            "enabled": self.enabled,
            "source": self.source.value,
            "simulation_time": self.simulation_time,
            "event_id": self.event_id,
            "reason": self.reason,
            "expires_at_seconds": self.expires_at_seconds,
            "provenance": self.provenance,
        }

    @classmethod
    def from_dict(cls, record: dict[str, Any]) -> PumpOverride:
        """Restore an override from a checkpoint record."""
        return cls(
            link_name=str(record["link_name"]),
            enabled=bool(record["enabled"]),
            source=PumpOverrideSource(record["source"]),
            simulation_time=float(record["simulation_time"]),
            event_id=record.get("event_id"),
            reason=record.get("reason"),
            expires_at_seconds=record.get("expires_at_seconds"),
            provenance=str(record.get("provenance", "scenario_event")),
        )


@dataclass(frozen=True)
class PumpLinkState:
    """Effective pump state selected by the override precedence rules."""

    link_name: str
    enabled: bool
    source: PumpOverrideSource
    provenance: str
    reason: Optional[str]
    expires_at_seconds: Optional[float]
    precedence: int


class PumpOverrideRegistry:
    """Deterministic, checkpointable pump override state machine."""

    def __init__(self) -> None:
        self._overrides: dict[str, PumpOverride] = {}

    def records(self) -> tuple[PumpOverride, ...]:
        """Return active overrides in deterministic link-name order."""
        return tuple(self._overrides[name] for name in sorted(self._overrides))

    def set_disruption(
        self,
        link_name: str,
        simulation_time: float,
        *,
        event_id: Optional[str] = None,
        duration_seconds: Optional[float] = None,
    ) -> PumpOverride:
        """Record a disruption: closed until a repair event replaces it."""
        override = PumpOverride(
            link_name=link_name,
            enabled=False,
            source=PumpOverrideSource.DISRUPTION,
            simulation_time=simulation_time,
            event_id=event_id,
            reason="water_disruption event closed the pump link",
            expires_at_seconds=(
                None
                if duration_seconds is None
                else float(simulation_time) + float(duration_seconds)
            ),
            provenance="scenario_event",
        )
        self._overrides[link_name] = override
        return override

    def set_repair(
        self,
        link_name: str,
        simulation_time: float,
        *,
        macro_step_seconds: int,
        event_id: Optional[str] = None,
        duration_seconds: Optional[float] = None,
    ) -> PumpOverride:
        """Record a repair and clear the disruption it replaces.

        The repaired link is forced open for one macro step by default so a
        hydraulic solve can recover carried tank state. Afterwards the
        override expires and the coupling decision governs the pump again.
        """
        self._overrides.pop(link_name, None)
        lifetime = (
            float(macro_step_seconds)
            if duration_seconds is None
            else float(duration_seconds)
        )
        if lifetime <= 0.0:
            raise ValueError("repair override lifetime must be positive")
        override = PumpOverride(
            link_name=link_name,
            enabled=True,
            source=PumpOverrideSource.REPAIR,
            simulation_time=simulation_time,
            event_id=event_id,
            reason=(
                "repair_complete event reopened the pump link; coupling "
                "resumes after override expiry"
            ),
            expires_at_seconds=float(simulation_time) + lifetime,
            provenance="scenario_event",
        )
        self._overrides[link_name] = override
        return override

    def set_config(
        self, link_name: str, enabled: bool, simulation_time: float
    ) -> PumpOverride:
        """Record a configured forced link status as the lowest-priority owner."""
        override = PumpOverride(
            link_name=link_name,
            enabled=enabled,
            source=PumpOverrideSource.CONFIG,
            simulation_time=simulation_time,
            reason="configured forced_link_status",
            provenance="adapter_configuration",
        )
        self._overrides[link_name] = override
        return override

    def expire(self, simulation_time: float) -> tuple[PumpOverride, ...]:
        """Drop overrides whose expiry has been reached."""
        expired = [
            override
            for override in self._overrides.values()
            if override.expires_at_seconds is not None
            and float(simulation_time) + EXPIRY_TOLERANCE_SECONDS
            >= float(override.expires_at_seconds)
        ]
        for override in expired:
            self._overrides.pop(override.link_name, None)
        return tuple(sorted(expired, key=lambda item: item.link_name))

    def effective_state(
        self,
        link_name: str,
        simulation_time: float,
        *,
        coupling_enabled: Optional[bool],
        configured_enabled: bool,
    ) -> PumpLinkState:
        """Select the governing state and explain its provenance."""
        self.expire(simulation_time)
        candidates = [
            override
            for override in self._overrides.values()
            if override.link_name == link_name
        ]
        if candidates:
            chosen = max(
                candidates,
                key=lambda item: (
                    item.precedence,
                    item.simulation_time,
                    item.source.value,
                ),
            )
            return PumpLinkState(
                link_name=link_name,
                enabled=chosen.enabled,
                source=chosen.source,
                provenance=chosen.provenance,
                reason=chosen.reason,
                expires_at_seconds=chosen.expires_at_seconds,
                precedence=chosen.precedence,
            )
        if coupling_enabled is not None:
            return PumpLinkState(
                link_name=link_name,
                enabled=coupling_enabled,
                source=PumpOverrideSource.COUPLING,
                provenance="derived_coupling",
                reason="coupling decision governs this pump",
                expires_at_seconds=None,
                precedence=_SOURCE_PRECEDENCE[PumpOverrideSource.COUPLING],
            )
        return PumpLinkState(
            link_name=link_name,
            enabled=configured_enabled,
            source=PumpOverrideSource.TEMPLATE,
            provenance="adapter_configuration",
            reason="no event override or coupling decision is active",
            expires_at_seconds=None,
            precedence=_SOURCE_PRECEDENCE[PumpOverrideSource.TEMPLATE],
        )

    def checkpoint(self) -> list[dict[str, Any]]:
        """Return serialized override state."""
        return [override.as_dict() for override in self.records()]

    def restore(self, records: list[dict[str, Any]]) -> None:
        """Restore override state from serialized records."""
        self._overrides = {
            override.link_name: override
            for override in (PumpOverride.from_dict(record) for record in records)
        }
