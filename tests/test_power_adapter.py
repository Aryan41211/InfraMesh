"""Tests for adapters/power/power_adapter.py.

These tests verify the power adapter contract. They validate:

* Synthetic build composition (2 buses, 1 line, 1 generator, 1 load)
* Service port creation with correct units and directions
* Dependency creation with ASSUMED provenance
* Adapter validation (P2 gate): asset validity, port references,
  dependency graph acyclicity, config hash determinism
* Graceful degradation when pandapower is not installed
* Config hash determinism
"""

from __future__ import annotations

import pytest

try:  # optional solver dependency
    import pandapower as pp
except ImportError:  # pragma: no cover - exercised only without pandapower
    pp = None

from adapters.power import PowerAdapter, PowerAdapterConfig
from adapters.power.power_adapter import PANDAPOWER_AVAILABLE, PANDAPOWER_VERSION
from domain.asset import AssetDomain, AssetType
from domain.dependency import Dependency, DependencyResponse
from domain.ids import AssetId
from domain.port import PortDirection
from domain.provenance import Provenance
from domain.serialization import model_hash
from domain.topology import TopologyDomain
from domain.units import KILOWATT, MEGAWATT, PU


# ---------------------------------------------------------------------------
# Build from synthetic (no pandapower required)
# ---------------------------------------------------------------------------


def test_build_from_synthetic_creates_expected_composition():
    """Synthetic build produces the documented power network composition."""
    adapter = PowerAdapter()
    result = adapter.build()

    assert result.status == "ready"
    assert len(result.assets) == 5

    # Count by type
    buses = [a for a in result.assets if a.asset_type == AssetType.BUS]
    lines = [a for a in result.assets if a.asset_type == AssetType.LINE]
    gens = [a for a in result.assets if a.asset_type == AssetType.GENERATOR]
    loads = [a for a in result.assets if a.asset_type == AssetType.LOAD]

    assert len(buses) == 2
    assert len(lines) == 1
    assert len(gens) == 1
    assert len(loads) == 1

    # All assets are in the power domain
    assert all(a.domain == AssetDomain.POWER for a in result.assets)

    # Topology: 2 nodes, 1 edge
    assert result.topology is not None
    assert result.topology.node_count() == 2
    assert result.topology.edge_count() == 1


def test_build_from_synthetic_creates_service_ports():
    """Synthetic build creates service ports with correct units/directions."""
    adapter = PowerAdapter()
    result = adapter.build()

    assert len(result.ports) == 4

    # All ports are power service type
    assert all(p.service_type == "power" for p in result.ports)

    # Two PROVIDES (bus power_available, gen supply_mw)
    provides = [p for p in result.ports if p.direction == PortDirection.PROVIDES]
    consumes = [p for p in result.ports if p.direction == PortDirection.CONSUMES]
    assert len(provides) == 3
    assert len(consumes) == 1

    # Units: buses use KILOWATT, generator uses MEGAWATT
    bus_ports = [p for p in provides if "power_available" in p.port_id.value]
    gen_ports = [p for p in provides if "supply_mw" in p.port_id.value]
    assert all(p.unit == KILOWATT for p in bus_ports)
    assert all(p.unit == MEGAWATT for p in gen_ports)
    assert consumes[0].unit == MEGAWATT


def test_build_from_synthetic_creates_assumed_dependency():
    """Synthetic build creates one ASSUMED dependency (gen -> bus)."""
    adapter = PowerAdapter()
    result = adapter.build()

    assert len(result.dependencies) == 1
    dep = result.dependencies[0]
    assert dep.provenance == Provenance.ASSUMED
    assert dep.service_type == "power"
    assert dep.unit == MEGAWATT
    assert dep.response_function == DependencyResponse.ASSUMED_CUSTOM


def test_build_from_synthetic_deterministic():
    """Two synthetic builds produce identical assets/ports/dependencies."""
    adapter1 = PowerAdapter()
    adapter2 = PowerAdapter()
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
    adapter = PowerAdapter()
    adapter.build()
    assert adapter.validate() is True
    assert adapter.status == "validated"


def test_validate_raises_without_build():
    """validate() raises AdapterValidationError if build() not called."""
    from adapters.base import AdapterValidationError

    adapter = PowerAdapter()
    with pytest.raises(AdapterValidationError, match="has not been built"):
        adapter.validate()


def test_config_hash_deterministic():
    """config_hash() is deterministic for identical config."""
    adapter1 = PowerAdapter(PowerAdapterConfig(macro_step_seconds=300))
    adapter2 = PowerAdapter(PowerAdapterConfig(macro_step_seconds=300))
    h1 = adapter1.config_hash()
    h2 = adapter2.config_hash()
    assert h1 == h2
    assert len(h1) == 64  # SHA-256 hex


def test_config_hash_changes_with_config():
    """Different configs produce different config hashes."""
    adapter1 = PowerAdapter(PowerAdapterConfig(macro_step_seconds=300))
    adapter2 = PowerAdapter(PowerAdapterConfig(macro_step_seconds=600))
    assert adapter1.config_hash() != adapter2.config_hash()


# ---------------------------------------------------------------------------
# Graceful degradation without pandapower
# ---------------------------------------------------------------------------


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_build_with_pandapower_input_when_available_works():
    """build(None) works (synthetic); build(object) works when pandapower installed."""
    adapter = PowerAdapter()

    # build() with None -> synthetic (works)
    result = adapter.build(None)
    assert result.status == "ready"

    # build() with a real pandapower network -> works
    net = pp.create_empty_network()
    pp.create_bus(net, vn_kv=20.0)
    pp.create_bus(net, vn_kv=20.0)
    result2 = adapter.build(net)
    assert result2.status == "ready"
    assert len(result2.assets) >= 2
    assert result2.solver_version == PANDAPOWER_VERSION


def test_pandapower_available_flag():
    """PANDAPOWER_AVAILABLE reflects whether pandapower can be imported."""
    assert PANDAPOWER_AVAILABLE is (pp is not None)


# ---------------------------------------------------------------------------
# Property schema validation via canonical Asset
# ---------------------------------------------------------------------------


def test_bus_properties_match_schema():
    """Bus assets carry nominal_voltage_kv as a float property."""
    adapter = PowerAdapter()
    result = adapter.build()
    buses = [a for a in result.assets if a.asset_type == AssetType.BUS]
    for bus in buses:
        assert "nominal_voltage_kv" in bus.properties
        assert isinstance(bus.properties["nominal_voltage_kv"], float)


def test_line_properties_match_schema():
    """Line assets carry length_km and impedance as float properties."""
    adapter = PowerAdapter()
    result = adapter.build()
    lines = [a for a in result.assets if a.asset_type == AssetType.LINE]
    assert len(lines) == 1
    line = lines[0]
    assert "length_km" in line.properties
    assert "impedance" in line.properties
    assert isinstance(line.properties["length_km"], float)
    assert isinstance(line.properties["impedance"], float)


def test_generator_properties_match_schema():
    """Generator assets carry capacity_mw as a float property."""
    adapter = PowerAdapter()
    result = adapter.build()
    gens = [a for a in result.assets if a.asset_type == AssetType.GENERATOR]
    assert len(gens) == 1
    assert "capacity_mw" in gens[0].properties
    assert isinstance(gens[0].properties["capacity_mw"], float)


def test_load_properties_match_schema():
    """Load assets carry demand_mw as a float property."""
    adapter = PowerAdapter()
    result = adapter.build()
    loads = [a for a in result.assets if a.asset_type == AssetType.LOAD]
    assert len(loads) == 1
    assert "demand_mw" in loads[0].properties
    assert isinstance(loads[0].properties["demand_mw"], float)


# ---------------------------------------------------------------------------
# Dependency response function validation
# ---------------------------------------------------------------------------


def test_dependency_response_function_is_assumed_custom_for_synthetic():
    """Synthetic dependencies use ASSUMED_CUSTOM response function."""
    adapter = PowerAdapter()
    result = adapter.build()
    dep = result.dependencies[0]
    assert dep.response_function == DependencyResponse.ASSUMED_CUSTOM
    assert dep.is_assumed is True


def test_dependency_thresholds_satisfy_hysteresis():
    """Dependency fail/restore thresholds satisfy hysteresis (restore >= fail)."""
    adapter = PowerAdapter()
    result = adapter.build()
    dep = result.dependencies[0]
    assert dep.restore_threshold >= dep.fail_threshold


# ---------------------------------------------------------------------------
# Model hash of adapter result
# ---------------------------------------------------------------------------


def test_adapter_result_is_hashable():
    """Adapter result assets/ports/dependencies can be model-hashed."""
    adapter = PowerAdapter()
    result = adapter.build()
    for asset in result.assets:
        h = model_hash(asset)
        assert len(h) == 64
    for port in result.ports:
        h = model_hash(port)
        assert len(h) == 64
    for dep in result.dependencies:
        h = model_hash(dep)
        assert len(h) == 64
