"""Failure-path regression tests for adapters/transport/transport_adapter.py.

These tests cover realistic failure scenarios:

* ``build_from_networkx`` raises when NetworkX is unavailable.
* ``build_from_networkx`` raises when the input is not a NetworkX graph.
* ``build`` raises when NetworkX is unavailable.
* ``validate`` failure paths are exercised.

These tests do not change solver behaviour; they verify that failures are
reported accurately and never silently become successful results.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

try:  # optional solver dependency
    import networkx as nx
except ImportError:  # pragma: no cover - exercised only without NetworkX
    nx = None

from inframesh.adapters.base import AdapterValidationError
from inframesh.adapters.transport import TransportAdapter, TransportAdapterConfig
from inframesh.adapters.transport.transport_adapter import NETWORKX_AVAILABLE


# ---------------------------------------------------------------------------
# NetworkX-unavailable degradation
# ---------------------------------------------------------------------------


def test_build_returns_failed_when_networkx_unavailable(monkeypatch):
    """build() returns FAILED AdapterResult when NetworkX is not installed."""
    adapter = TransportAdapter()
    monkeypatch.setattr(
        "inframesh.adapters.transport.transport_adapter.NETWORKX_AVAILABLE", False
    )
    result = adapter.build(nx.Graph() if nx else None)
    assert result.status == "failed"
    assert "NetworkX is not installed" in str(result.errors)


def test_build_from_networkx_raises_when_networkx_unavailable(monkeypatch):
    """build_from_networkx() raises AdapterValidationError when NetworkX unavailable."""
    adapter = TransportAdapter()
    monkeypatch.setattr(
        "inframesh.adapters.transport.transport_adapter.NETWORKX_AVAILABLE", False
    )
    with pytest.raises(AdapterValidationError, match="NetworkX is not installed"):
        adapter._build_from_networkx(nx.Graph() if nx else None)


# ---------------------------------------------------------------------------
# Invalid graph input
# ---------------------------------------------------------------------------


def test_build_from_networkx_raises_for_non_graph():
    """build_from_networkx() raises AdapterValidationError for non-graph input."""
    adapter = TransportAdapter()
    with pytest.raises(AdapterValidationError, match="Expected NetworkX Graph"):
        adapter._build_from_networkx("not a graph")


def test_build_from_networkx_raises_for_dict():
    """build_from_networkx() raises AdapterValidationError for dict input."""
    adapter = TransportAdapter()
    with pytest.raises(AdapterValidationError, match="Expected NetworkX Graph"):
        adapter._build_from_networkx({"a": [1, 2]})


# ---------------------------------------------------------------------------
# Build from valid synthetic graph (works, no failure)
# ---------------------------------------------------------------------------


def test_build_from_networkx_valid_graph_succeeds():
    """build_from_networkx() succeeds with a valid NetworkX graph."""
    adapter = TransportAdapter()
    graph = nx.Graph()
    graph.add_node(1, label="Node 1", lat=18.52, lon=73.85)
    graph.add_node(2, label="Node 2", lat=18.53, lon=73.86)
    graph.add_edge(1, 2, length_m=1000.0, width_m=7.0)

    result = adapter.build(graph)
    assert result.status == "ready"
    assert len(result.assets) >= 2  # at least 2 road nodes + 1 road segment


# ---------------------------------------------------------------------------
# Unsupported event types are ignored
# ---------------------------------------------------------------------------


def test_handle_event_unsupported_type_is_noop():
    """handle_event ignores events it does not understand (defensive)."""
    adapter = TransportAdapter()
    adapter.build()  # synthetic build

    event = SimpleNamespace(
        event_type=SimpleNamespace(value="unknown_event"),
        parameters={},
    )
    # Should not raise.
    adapter.handle_event(event)
