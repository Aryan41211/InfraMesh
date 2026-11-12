"""Power domain adapter.

Translates pandapower networks into the canonical Asset / ServicePort /
Dependency contracts. Degrades gracefully when pandapower is not
installed; document installation and licensing requirements in
adapters/power/README.md.
"""

from .power_adapter import PowerAdapter, PowerAdapterConfig

__all__ = ["PowerAdapter", "PowerAdapterConfig"]
