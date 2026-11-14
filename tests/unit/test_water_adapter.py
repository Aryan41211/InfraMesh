"""Tests for adapters/water/water_adapter.py.

These tests verify the water adapter contract. They validate:

* Synthetic build composition (1 reservoir, 1 tank, 2 junctions, 2 pipes, 1 pump)
* Service port creation with correct units and directions
* Dependency creation with ASSUMED provenance and hysteresis
* Adapter validation (P2 gate): asset validity, port references,
  dependency graph acyclicity, config hash determinism
* Graceful degradation when WNTR is not installed
* Config hash determinism
"""

from __future__ import annotations

import os

import pytest

try:  # optional solver dependency
    import wntr
    import wntr.network
except ImportError:  # pragma: no cover - exercised only without WNTR
    wntr = None

from inframesh.adapters.water import WaterAdapter, WaterAdapterConfig
from inframesh.adapters.water.water_adapter import WNTR_AVAILABLE, WNTR_VERSION
from inframesh.domain.asset import AssetDomain, AssetType
from inframesh.domain.port import PortDirection
from inframesh.domain.provenance import Provenance
from inframesh.domain.units import KILOPASCAL


# ---------------------------------------------------------------------------
# Build from synthetic (no WNTR required)
# ---------------------------------------------------------------------------


def test_build_from_synthetic_creates_expected_composition():
    """Synthetic build produces the documented water network composition."""
    adapter = WaterAdapter()
    result = adapter.build()

    assert result.status == "ready"
    assert len(result.assets) == 7

    reservoirs = [a for a in result.assets if a.asset_type == AssetType.RESERVOIR]
    tanks = [a for a in result.assets if a.asset_type == AssetType.TANK]
    junctions = [a for a in result.assets if a.asset_type == AssetType.JUNCTION]
    pipes = [a for a in result.assets if a.asset_type == AssetType.PIPE]
    pumps = [a for a in result.assets if a.asset_type == AssetType.PUMP]

    assert len(reservoirs) == 1
    assert len(tanks) == 1
    assert len(junctions) == 2
    assert len(pipes) == 2
    assert len(pumps) == 1

    # All assets are in the water domain
    assert all(a.domain == AssetDomain.WATER for a in result.assets)

    # Topology: 4 nodes (1 reservoir, 1 tank, 2 junctions), 2 edges (2 pipes)
    assert result.topology is not None
    assert result.topology.node_count() == 4
    assert result.topology.edge_count() == 2


def test_build_from_synthetic_creates_service_ports():
    """Synthetic build creates service ports with correct units/directions."""
    adapter = WaterAdapter()
    result = adapter.build()

    assert len(result.ports) == 4

    # Two PROVIDES (pump water_flow, reservoir pressure_service)
    # Two CONSUMES (junction_a pressure_consumed, junction_b pressure_consumed)
    provides = [p for p in result.ports if p.direction == PortDirection.PROVIDES]
    consumes = [p for p in result.ports if p.direction == PortDirection.CONSUMES]
    assert len(provides) == 2
    assert len(consumes) == 2

    # All ports use KILOPASCAL
    assert all(p.unit == KILOPASCAL for p in result.ports)

    # All ports are pressure or water_flow service type
    assert all(p.service_type in ("pressure", "water_flow") for p in result.ports)


def test_build_from_synthetic_creates_assumed_dependencies():
    """Synthetic build creates two ASSUMED dependencies."""
    adapter = WaterAdapter()
    result = adapter.build()

    assert len(result.dependencies) == 2
    for dep in result.dependencies:
        assert dep.provenance == Provenance.ASSUMED
        assert dep.service_type == "pressure"
        assert dep.unit == KILOPASCAL
        assert dep.response_function is not None
        assert dep.restore_threshold >= dep.fail_threshold


def test_build_from_synthetic_deterministic():
    """Two synthetic builds produce identical assets/ports/dependencies."""
    adapter1 = WaterAdapter()
    adapter2 = WaterAdapter()
    r1 = adapter1.build()
    r2 = adapter2.build()

    assert [a.label for a in r1.assets] == [a.label for a in r2.assets]
    assert [p.port_id.value for p in r1.ports] == [p.port_id.value for p in r2.ports]
    assert [d.dependency_id.value for d in r1.dependencies] == [
        d.dependency_id.value for d in r2.dependencies
    ]


# ---------------------------------------------------------------------------
# Adapter validation (P2 gate)
# ---------------------------------------------------------------------------


def test_validate_passes_for_synthetic_build():
    """validate() passes after a successful synthetic build."""
    adapter = WaterAdapter()
    adapter.build()
    assert adapter.validate() is True
    assert adapter.status == "validated"


def test_validate_raises_without_build():
    """validate() raises AdapterValidationError if build() not called."""
    from inframesh.adapters.base import AdapterValidationError

    adapter = WaterAdapter()
    with pytest.raises(AdapterValidationError, match="has not been built"):
        adapter.validate()


def test_config_hash_deterministic():
    """config_hash() is deterministic for identical config."""
    adapter1 = WaterAdapter(WaterAdapterConfig(macro_step_seconds=300))
    adapter2 = WaterAdapter(WaterAdapterConfig(macro_step_seconds=300))
    h1 = adapter1.config_hash()
    h2 = adapter2.config_hash()
    assert h1 == h2
    assert len(h1) == 64  # SHA-256 hex


def test_config_hash_changes_with_config():
    """Different configs produce different config hashes."""
    adapter1 = WaterAdapter(WaterAdapterConfig(macro_step_seconds=300))
    adapter2 = WaterAdapter(WaterAdapterConfig(macro_step_seconds=600))
    assert adapter1.config_hash() != adapter2.config_hash()


# ---------------------------------------------------------------------------
# Graceful degradation without WNTR
# ---------------------------------------------------------------------------


@pytest.mark.skipif(wntr is None, reason="WNTR not installed")
def test_build_with_wntr_input_when_available_works():
    """build(None) works (synthetic); build(object) works when WNTR installed."""
    adapter = WaterAdapter()

    # build() with None -> synthetic (works)
    result = adapter.build(None)
    assert result.status == "ready"

    # build() with a real WNTR network -> works. Resolve the bundled
    # Net3 fixture relative to the installed package so the test is
    # portable across operating systems and Python environments.
    inp = os.path.join(
        os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp"
    )
    wn = wntr.network.WaterNetworkModel(inp)
    result2 = adapter.build(wn)
    assert result2.status == "ready"
    assert len(result2.assets) >= 5
    assert result2.solver_version == WNTR_VERSION


def test_wntr_available_flag():
    """WNTR_AVAILABLE reflects whether WNTR can be imported."""
    assert WNTR_AVAILABLE is (wntr is not None)


# ---------------------------------------------------------------------------
# Property schema validation via canonical Asset
# ---------------------------------------------------------------------------


def test_reservoir_properties_match_schema():
    """Reservoir assets carry level_m as a float property."""
    adapter = WaterAdapter()
    result = adapter.build()
    reservoirs = [a for a in result.assets if a.asset_type == AssetType.RESERVOIR]
    assert len(reservoirs) == 1
    assert "level_m" in reservoirs[0].properties
    assert isinstance(reservoirs[0].properties["level_m"], float)


def test_tank_properties_match_schema():
    """Tank assets carry diameter_m and level_m as float properties."""
    adapter = WaterAdapter()
    result = adapter.build()
    tanks = [a for a in result.assets if a.asset_type == AssetType.TANK]
    assert len(tanks) == 1
    assert "diameter_m" in tanks[0].properties
    assert "level_m" in tanks[0].properties
    assert isinstance(tanks[0].properties["diameter_m"], float)
    assert isinstance(tanks[0].properties["level_m"], float)


def test_junction_properties_match_schema():
    """Junction assets carry elevation_m as a float property."""
    adapter = WaterAdapter()
    result = adapter.build()
    junctions = [a for a in result.assets if a.asset_type == AssetType.JUNCTION]
    assert len(junctions) == 2
    for j in junctions:
        assert "elevation_m" in j.properties
        assert isinstance(j.properties["elevation_m"], float)


def test_pipe_properties_match_schema():
    """Pipe assets carry diameter_mm, length_km, roughness as float properties."""
    adapter = WaterAdapter()
    result = adapter.build()
    pipes = [a for a in result.assets if a.asset_type == AssetType.PIPE]
    assert len(pipes) == 2
    for p in pipes:
        assert "diameter_mm" in p.properties
        assert "length_km" in p.properties
        assert "roughness" in p.properties
        assert isinstance(p.properties["diameter_mm"], float)
        assert isinstance(p.properties["length_km"], float)
        assert isinstance(p.properties["roughness"], float)


def test_pump_properties_match_schema():
    """Pump assets carry power_kw and head_m as float properties."""
    adapter = WaterAdapter()
    result = adapter.build()
    pumps = [a for a in result.assets if a.asset_type == AssetType.PUMP]
    assert len(pumps) == 1
    assert "power_kw" in pumps[0].properties
    assert "head_m" in pumps[0].properties
    assert isinstance(pumps[0].properties["power_kw"], float)
    assert isinstance(pumps[0].properties["head_m"], float)
