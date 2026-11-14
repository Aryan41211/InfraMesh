"""InfraMesh canonical domain model.

Public API for the shared infrastructure data model used by the power,
water and transport domain adapters.

This package intentionally imports nothing from FastAPI, pandapower, WNTR
or NetworkX so that the canonical model remains independent of any domain
solver (system_architecture.md: ``domain/`` has no FastAPI/solver imports).
"""

from .ids import AssetId, PortId, DependencyId, EdgeId, make_id
from .provenance import Provenance
from .units import Unit, Dimension, Quantity, DIMENSIONLESS, UNITLESS

__all__ = [
    "AssetId",
    "PortId",
    "DependencyId",
    "EdgeId",
    "make_id",
    "Provenance",
    "Unit",
    "Dimension",
    "Quantity",
    "DIMENSIONLESS",
    "UNITLESS",
]
