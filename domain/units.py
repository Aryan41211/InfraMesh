"""Engineering units with explicit dimensional validation.

Design rules:

* Use SI-derived units where practical (cosimulation_design.md §8).
* Every quantitative value carries ``value + unit + temporal support``.
* Prevent incompatible dimensional comparisons.
* Never perform silent unit conversion: conversions must be explicit.

Dimensions are expressed as a small closed set relevant to the MVP
(power, pressure, flow, dimensionless, time, length). A unit carries the
factor to convert *to* its dimension's base SI unit. Two units are
dimensionally compatible only when they share the same dimension.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Dimension:
    """A physical dimension (power, pressure, ...)."""

    name: str
    base_unit: str  # symbol of the base SI-ish unit for this dimension


# Dimensions used by the MVP service ports (mvp_domain_spec.md §3).
POWER = Dimension(name="power", base_unit="kW")
PRESSURE = Dimension(name="pressure", base_unit="kPa")
FLOW = Dimension(name="flow", base_unit="m3/h")
TIME = Dimension(name="time", base_unit="s")
LENGTH = Dimension(name="length", base_unit="m")
DIMENSIONLESS = Dimension(name="dimensionless", base_unit="1")


@dataclass(frozen=True)
class Unit:
    """A unit of measure with an explicit dimension.

    ``to_base`` multiplies a value in this unit to obtain the value in the
    dimension's base unit. Example: ``Unit("psi", "psi", PRESSURE, 6.89476)``
    means 1 psi = 6.89476 kPa.
    """

    symbol: str
    name: str
    dimension: Dimension
    to_base: float = 1.0

    def is_compatible_with(self, other: "Unit") -> bool:
        """True if this unit and ``other`` share the same dimension."""
        return self.dimension is other.dimension

    def to_base_value(self, value: float) -> float:
        """Convert ``value`` in this unit to the dimension base unit."""
        return value * self.to_base

    def from_base_value(self, base_value: float) -> float:
        """Convert a base-unit value into this unit."""
        return base_value / self.to_base


# ---------------------------------------------------------------------------
# Common units (SI-derived where practical).
# ---------------------------------------------------------------------------
KILOWATT = Unit(symbol="kW", name="kilowatt", dimension=POWER, to_base=1.0)
MEGAWATT = Unit(symbol="MW", name="megawatt", dimension=POWER, to_base=1000.0)

KILOPASCAL = Unit(symbol="kPa", name="kilopascal", dimension=PRESSURE, to_base=1.0)
PASCAL = Unit(symbol="Pa", name="pascal", dimension=PRESSURE, to_base=0.001)
PSI = Unit(symbol="psi", name="pound per square inch", dimension=PRESSURE, to_base=6.89476)

CUBIC_METER_PER_HOUR = Unit(
    symbol="m3/h", name="cubic metre per hour", dimension=FLOW, to_base=1.0
)
LITER_PER_SECOND = Unit(
    symbol="L/s", name="litre per second", dimension=FLOW, to_base=3.6
)

SECOND = Unit(symbol="s", name="second", dimension=TIME, to_base=1.0)
HOUR = Unit(symbol="h", name="hour", dimension=TIME, to_base=3600.0)

METER = Unit(symbol="m", name="metre", dimension=LENGTH, to_base=1.0)
KILOMETER = Unit(symbol="km", name="kilometre", dimension=LENGTH, to_base=1000.0)

UNITLESS = Unit(
    symbol="1", name="dimensionless", dimension=DIMENSIONLESS, to_base=1.0
)
PERCENT = Unit(symbol="%", name="percent", dimension=DIMENSIONLESS, to_base=0.01)
PU = Unit(symbol="pu", name="per-unit", dimension=DIMENSIONLESS, to_base=1.0)

# Alias for readability in service-port definitions.
DIMENSIONLESS_UNIT = UNITLESS


@dataclass(frozen=True)
class Quantity:
    """A measured quantity: ``value + unit + temporal_support``."""

    value: float
    unit: Unit
    temporal_support: str  # "instantaneous" | "interval_average" | "interval_total"

    def __post_init__(self) -> None:
        allowed = {"instantaneous", "interval_average", "interval_total"}
        if self.temporal_support not in allowed:
            raise ValueError(
                f"temporal_support must be one of {sorted(allowed)}, "
                f"got {self.temporal_support!r}"
            )
        if math.isnan(self.value) or math.isinf(self.value):
            raise ValueError(
                f"Quantity value must be finite, got {self.value!r} "
                "(NaN and infinite values are rejected)"
            )

    def to_base(self) -> "Quantity":
        """Return a new Quantity expressed in the dimension base unit."""
        base_unit = _base_unit_for(self.unit)
        base_value = self.unit.to_base_value(self.value)
        return Quantity(
            value=base_unit.from_base_value(base_value),
            unit=base_unit,
            temporal_support=self.temporal_support,
        )

    def convert_to(self, target: "Unit") -> "Quantity":
        """Explicitly convert to ``target``.

        Raises ``ValueError`` if the units are not dimensionally compatible.
        No silent conversion is ever performed.
        """
        if not self.unit.is_compatible_with(target):
            raise ValueError(
                f"Cannot convert {self.unit.symbol} ({self.unit.dimension.name}) "
                f"to {target.symbol} ({target.dimension.name}): "
                f"incompatible dimensions"
            )
        base_value = self.unit.to_base_value(self.value)
        return Quantity(
            value=target.from_base_value(base_value),
            unit=target,
            temporal_support=self.temporal_support,
        )

    def __add__(self, other: "Quantity") -> "Quantity":
        if not self.unit.is_compatible_with(other.unit):
            raise ValueError(
                f"Cannot add {self.unit.symbol} and {other.unit.symbol}: "
                f"incompatible dimensions"
            )
        base = self.unit.to_base_value(self.value) + other.unit.to_base_value(
            other.value
        )
        return Quantity(
            value=self.unit.from_base_value(base),
            unit=self.unit,
            temporal_support=self.temporal_support,
        )

    def __sub__(self, other: "Quantity") -> "Quantity":
        return self + Quantity(
            value=-other.value,
            unit=other.unit,
            temporal_support=other.temporal_support,
        )


def _base_unit_for(unit: Unit) -> Unit:
    """Return the Unit whose symbol equals the dimension base_unit."""
    # Small lookup of the registered base units.
    _BASE_BY_DIM = {
        POWER: KILOWATT,
        PRESSURE: KILOPASCAL,
        FLOW: CUBIC_METER_PER_HOUR,
        TIME: SECOND,
        LENGTH: METER,
        DIMENSIONLESS: UNITLESS,
    }
    return _BASE_BY_DIM[unit.dimension]
