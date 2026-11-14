"""Water domain adapter.

Translates WNTR/EPANET water network models into the canonical Asset /
ServicePort / Dependency contracts. Degrades gracefully when WNTR is
not installed; document installation and licensing requirements in
adapters/water/README.md.
"""

from .water_adapter import WaterAdapter, WaterAdapterConfig

__all__ = ["WaterAdapter", "WaterAdapterConfig"]
