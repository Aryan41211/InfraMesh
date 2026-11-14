"""Transport domain adapter.

Translates OSM / NetworkX road graph models into the canonical Asset /
ServicePort / Dependency contracts. NetworkX is installed in this
environment, so the adapter can build from real road graph data as well
as synthetic fixtures.

See adapters/transport/README.md for installation and licensing requirements.
"""

from .transport_adapter import TransportAdapter, TransportAdapterConfig

__all__ = ["TransportAdapter", "TransportAdapterConfig"]
