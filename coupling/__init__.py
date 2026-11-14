"""Cross-domain coupling contracts and response models.

A coupling describes how a consumer asset's operating condition depends
on a supplier service port. Couplings are deliberately separate from
adapters:

* an adapter translates one solver-native network into canonical
  ``domain`` assets and ports;
* a coupling consumes canonical port availability and produces a typed
  operating condition for a consumer asset.

This package depends only on ``domain``; it must not import adapters or
solvers. The simulation coordinator owns coupling evaluation ordering.
"""

from .contracts import (
    CouplingPortPair,
    PumpPowerDecision,
    PumpRating,
    PumpResponseModel,
)
from .pump_power import PumpPowerCoupling

__all__ = [
    "CouplingPortPair",
    "PumpPowerCoupling",
    "PumpPowerDecision",
    "PumpRating",
    "PumpResponseModel",
]
