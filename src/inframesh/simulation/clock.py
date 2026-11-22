"""Coordinator-owned simulation time representation.

InfraMesh uses one simulation time authority: the simulation coordinator.
This module does not run or tick a clock; it provides the deterministic time
representation owned by that coordinator.

Units and conversion boundaries
-------------------------------
* Scenario, coordinator, adapter and dependency times are seconds since
  ``t0``.
* Recovery schedules are hours since ``t0`` and must cross
  :func:`hours_to_seconds` before entering the coordinator.
* Wall-clock duration is never represented here.
* Seconds are converted to integer microseconds once, using explicit
  ``ROUND_HALF_UP`` rounding. All ordering, due-time and horizon checks use
  those integers, so floating-point arithmetic cannot make an event early.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Union

MICROSECONDS_PER_SECOND = 1_000_000
SECONDS_PER_HOUR = 3600
TIME_ROUNDING = ROUND_HALF_UP

TimeValue = Union[int, float, Decimal, str]


def seconds_to_microseconds(
    seconds: TimeValue,
    *,
    field: str = "simulation_time",
    allow_negative: bool = False,
) -> int:
    """Convert seconds since ``t0`` to integer microseconds.

    Rounding is explicit and centralized here so every event, dependency
    delay and horizon check uses the same representation.
    """
    try:
        value = Decimal(str(seconds))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{field} must be a finite number of seconds") from exc
    if not value.is_finite():
        raise ValueError(f"{field} must be a finite number of seconds")
    if not allow_negative and value < 0:
        raise ValueError(f"{field} must be non-negative")

    rounded = (value * MICROSECONDS_PER_SECOND).to_integral_value(
        rounding=TIME_ROUNDING
    )
    return int(rounded)


def microseconds_to_seconds(microseconds: int) -> float:
    """Convert stored integer microseconds back to public float seconds."""
    return int(microseconds) / MICROSECONDS_PER_SECOND


def hours_to_seconds(hours: TimeValue, *, field: str = "hours") -> float:
    """Convert a recovery-schedule time in hours to coordinator seconds."""
    try:
        value = Decimal(str(hours))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{field} must be a finite number of hours") from exc
    if not value.is_finite():
        raise ValueError(f"{field} must be a finite number of hours")
    if value < 0:
        raise ValueError(f"{field} must be non-negative")
    return float(value * SECONDS_PER_HOUR)


@dataclass(frozen=True)
class SimulationClock:
    """Deterministic macro-time state owned by :class:`SimulationCoordinator`.

    The clock records a start and end horizon, a fixed macro-step duration and
    the current simulation instant. It never observes wall-clock time and is
    advanced only when the coordinator dispatches an event with a validated
    simulation timestamp.
    """

    start_time_us: int
    end_time_us: int
    macro_step_us: int
    current_time_us: int = 0

    def __post_init__(self) -> None:
        start = int(self.start_time_us)
        end = int(self.end_time_us)
        step = int(self.macro_step_us)
        current = int(self.current_time_us)
        if step <= 0:
            raise ValueError("macro_step_seconds must be positive")
        if end < start:
            raise ValueError("horizon_seconds must not precede start time")
        if not start <= current <= end:
            raise ValueError("current simulation time is outside the horizon")
        object.__setattr__(self, "start_time_us", start)
        object.__setattr__(self, "end_time_us", end)
        object.__setattr__(self, "macro_step_us", step)
        object.__setattr__(self, "current_time_us", current)

    @classmethod
    def from_config(
        cls,
        *,
        macro_step_seconds: TimeValue,
        horizon_seconds: TimeValue,
        start_seconds: TimeValue = 0.0,
    ) -> SimulationClock:
        """Build a clock from public seconds-based coordinator config."""
        start_us = seconds_to_microseconds(
            start_seconds, field="simulation_start_time"
        )
        end_us = seconds_to_microseconds(
            horizon_seconds, field="horizon_seconds"
        )
        step_us = seconds_to_microseconds(
            macro_step_seconds, field="macro_step_seconds"
        )
        return cls(
            start_time_us=start_us,
            end_time_us=end_us,
            macro_step_us=step_us,
            current_time_us=start_us,
        )

    @property
    def start_time_seconds(self) -> float:
        return microseconds_to_seconds(self.start_time_us)

    @property
    def end_time_seconds(self) -> float:
        return microseconds_to_seconds(self.end_time_us)

    @property
    def macro_step_seconds(self) -> float:
        return microseconds_to_seconds(self.macro_step_us)

    @property
    def current_time_seconds(self) -> float:
        return microseconds_to_seconds(self.current_time_us)

    @property
    def current_step_index(self) -> int:
        """Index of the macro step containing the current simulation time."""
        return self.step_index_for_microseconds(self.current_time_us)

    def validate_timestamp(
        self,
        seconds: TimeValue,
        *,
        field: str = "simulation_time",
    ) -> int:
        """Validate a public seconds timestamp and return its microseconds."""
        value_us = seconds_to_microseconds(seconds, field=field)
        return self.validate_microseconds(value_us, field=field)

    def validate_microseconds(self, microseconds: int, *, field: str) -> int:
        """Validate an integer timestamp against this clock's horizon."""
        value_us = int(microseconds)
        if not self.start_time_us <= value_us <= self.end_time_us:
            raise ValueError(
                f"{field} {microseconds_to_seconds(value_us)!r} is outside "
                f"simulation horizon "
                f"[{self.start_time_seconds!r}, {self.end_time_seconds!r}]"
            )
        return value_us

    def step_index_for_microseconds(self, microseconds: int) -> int:
        """Return the deterministic macro-step index for a timestamp."""
        return (int(microseconds) - self.start_time_us) // self.macro_step_us

    def advance_to_microseconds(self, microseconds: int) -> SimulationClock:
        """Return a clock advanced to a validated integer timestamp."""
        value_us = self.validate_microseconds(microseconds, field="simulation_time")
        return SimulationClock(
            start_time_us=self.start_time_us,
            end_time_us=self.end_time_us,
            macro_step_us=self.macro_step_us,
            current_time_us=value_us,
        )

    def advance_to_seconds(self, seconds: TimeValue) -> SimulationClock:
        """Return a clock advanced to a validated public seconds timestamp."""
        return self.advance_to_microseconds(
            seconds_to_microseconds(seconds, field="simulation_time")
        )

    def reset(self) -> SimulationClock:
        """Return a clock reset to the configured simulation start."""
        return SimulationClock(
            start_time_us=self.start_time_us,
            end_time_us=self.end_time_us,
            macro_step_us=self.macro_step_us,
            current_time_us=self.start_time_us,
        )

    def is_horizon_microseconds(self, microseconds: int) -> bool:
        """True when a timestamp is the final simulation boundary."""
        return int(microseconds) >= self.end_time_us

    def checkpoint(self) -> dict[str, int]:
        """Return a JSON-compatible checkpoint of clock state."""
        return {
            "start_time_us": self.start_time_us,
            "end_time_us": self.end_time_us,
            "macro_step_us": self.macro_step_us,
            "current_time_us": self.current_time_us,
        }

    @classmethod
    def from_checkpoint(cls, record: dict[str, int]) -> SimulationClock:
        """Restore a clock from a checkpoint record."""
        return cls(
            start_time_us=int(record["start_time_us"]),
            end_time_us=int(record["end_time_us"]),
            macro_step_us=int(record["macro_step_us"]),
            current_time_us=int(record["current_time_us"]),
        )
