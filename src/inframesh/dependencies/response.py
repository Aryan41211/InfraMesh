"""Response functions for dependency evaluation.

Defines how supplier availability fraction maps to consumer availability
fraction. Supported types:

* LINEAR: consumer = slope * supplier + intercept
* STEP: consumer = 1.0 if supplier >= threshold else 0.0
* PROPORTIONAL: consumer_fraction == supplier_fraction
* ASSUMED_CUSTOM: qualitative, to be swept in sensitivity analysis
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ResponseType(str, Enum):
    """Shape of the supplier->consumer response function."""

    LINEAR = "linear"
    STEP = "step"
    PROPORTIONAL = "proportional"
    ASSUMED_CUSTOM = "assumed_custom"


@dataclass(frozen=True)
class ResponseFunction:
    """A parameterised response function.

    For LINEAR: consumer = slope * supplier + intercept (clamped to [0,1]).
    For STEP: consumer = 1.0 if supplier >= step_threshold else 0.0.
    For PROPORTIONAL: consumer = supplier.
    For ASSUMED_CUSTOM: no quantitative mapping; sensitivity sweep required.
    """

    response_type: ResponseType
    slope: float = 1.0
    intercept: float = 0.0
    step_threshold: float = 0.5

    def evaluate(self, supplier_fraction: float) -> float:
        """Evaluate the response function for a given supplier availability.

        Args:
            supplier_fraction: supplier availability in [0, 1].

        Returns:
            Consumer availability fraction in [0, 1].
        """
        if self.response_type == ResponseType.PROPORTIONAL:
            return max(0.0, min(1.0, supplier_fraction))

        if self.response_type == ResponseType.STEP:
            return 1.0 if supplier_fraction >= self.step_threshold else 0.0

        if self.response_type == ResponseType.LINEAR:
            result = self.slope * supplier_fraction + self.intercept
            return max(0.0, min(1.0, result))

        # ASSUMED_CUSTOM: no quantitative mapping available
        # Return supplier fraction as a neutral placeholder; callers
        # should treat this as unspecified and run sensitivity analysis.
        return supplier_fraction
