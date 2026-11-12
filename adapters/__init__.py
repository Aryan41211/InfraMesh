"""InfraMesh domain adapters.

Adapters translate solver-native models (pandapower, WNTR/EPANET,
NetworkX/OSM) into the canonical Asset / ServicePort / Dependency
contracts defined in ``domain/``.

Adapters are intentionally solver-independent at the interface layer.
Solver-specific imports (pandapower, WNTR, NetworkX) live only inside the
individual adapter modules and are optional: an adapter must degrade
gracefully when its solver is not installed, and must document the
installation/licensing requirements.
"""

from .base import BaseAdapter, AdapterResult, AdapterValidationError

__all__ = [
    "BaseAdapter",
    "AdapterResult",
    "AdapterValidationError",
]
