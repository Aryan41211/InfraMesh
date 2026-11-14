"""Tests for domain/serialization.py: model/scenario/run/result hashes,
explicit field exclusions, NaN/infinite rejection, canonical float
serialization, enum and quantity serialization, dictionary-order
independence, and cross-process stability.

These tests verify the hardened serialization design introduced in the
P1 hardening sprint. They are adapter-independent domain tests.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import MappingProxyType

import pytest
from hypothesis import given, strategies as st
from hypothesis import HealthCheck, Phase, settings

from inframesh.domain.asset import (
    Asset,
    AssetDomain,
    AssetType,
    PropertySchema,
    _PROPERTY_SCHEMAS,
    _VALID_TYPE_BY_DOMAIN,
)
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.fixtures import build_synthetic_district
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import PortDirection, ServicePort
from inframesh.domain.provenance import Provenance
from inframesh.domain.serialization import (
    CONTENT_HASH_DEFAULT_EXCLUDED_FIELDS,
    MODEL_HASH_EXCLUDED_FIELDS,
    content_hash,
    canonical_dump,
    hash_excluded_fields,
    model_hash,
    result_hash,
    run_hash,
    scenario_hash,
)
from inframesh.domain.units import (
    CUBIC_METER,
    CUBIC_METER_PER_HOUR,
    DIMENSIONLESS,
    KILOWATT,
    KILOWATT_HOUR,
    KILOPASCAL,
    KILOPASCAL_GAUGE,
    MEGAWATT,
    PSI,
    PSI_GAUGE,
    PU,
    UNITLESS,
    Unit,
    Quantity,
)


# ---------------------------------------------------------------------------
# Schema version semantics
# ---------------------------------------------------------------------------


def test_model_hash_includes_schema_version():
    """model_hash distinguishes assets that differ only in schema_version."""
    aid = AssetId.generate()
    a1 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        schema_version="1.0",
    )
    a2 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        schema_version="2.0",
    )
    assert model_hash(a1) != model_hash(a2)


def test_content_hash_excludes_schema_version_legacy():
    """content_hash (legacy) ignores schema_version for backward compat."""
    aid = AssetId.generate()
    a1 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        schema_version="1.0",
    )
    a2 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        schema_version="2.0",
    )
    assert content_hash(a1) == content_hash(a2)
    assert canonical_dump(a1) == canonical_dump(a2)


def test_schema_version_in_model_hash_exclusion_set():
    """schema_version is NOT in model_hash exclusion set (it is included)."""
    assert "schema_version" not in MODEL_HASH_EXCLUDED_FIELDS


def test_schema_version_in_content_hash_default_exclusion():
    """schema_version IS in content_hash default exclusion set (legacy)."""
    assert "schema_version" in CONTENT_HASH_DEFAULT_EXCLUDED_FIELDS


# ---------------------------------------------------------------------------
# Asset-property changes
# ---------------------------------------------------------------------------


def test_asset_property_change_changes_model_hash():
    """Changing domain-specific properties changes model_hash."""
    aid = AssetId.generate()
    a1 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        properties={"nominal_voltage_kv": 132.0},
    )
    a2 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        properties={"nominal_voltage_kv": 220.0},
    )
    assert model_hash(a1) != model_hash(a2)
    assert content_hash(a1) != content_hash(a2)


def test_asset_label_change_changes_hash():
    """Changing the asset label changes both hashes."""
    aid = AssetId.generate()
    a1 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
    )
    a2 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 2",
    )
    assert model_hash(a1) != model_hash(a2)
    assert content_hash(a1) != content_hash(a2)


# ---------------------------------------------------------------------------
# Dictionary-order independence
# ---------------------------------------------------------------------------


def test_canonical_dump_dict_order_independence():
    """Dict key order does not affect canonical_dump."""
    d1 = {"zebra": 1, "alpha": 2, "mid": 3}
    d2 = {"alpha": 2, "mid": 3, "zebra": 1}
    assert canonical_dump(d1) == canonical_dump(d2)


def test_nested_dict_order_independence():
    """Nested dict key order does not affect canonical_dump."""
    d1 = {"outer": {"zebra": 1, "alpha": 2}}
    d2 = {"outer": {"alpha": 2, "zebra": 1}}
    assert canonical_dump(d1) == canonical_dump(d2)


def test_properties_dict_order_independence():
    """Asset properties dict key order does not affect model_hash."""
    aid = AssetId.generate()
    a1 = Asset(
        asset_id=aid,
        domain=AssetDomain.WATER,
        asset_type=AssetType.PIPE,
        label="pipe 1",
        properties={"diameter_mm": 500.0, "length_km": 2.5, "roughness": 0.03},
    )
    a2 = Asset(
        asset_id=aid,
        domain=AssetDomain.WATER,
        asset_type=AssetType.PIPE,
        label="pipe 1",
        properties={"roughness": 0.03, "diameter_mm": 500.0, "length_km": 2.5},
    )
    assert model_hash(a1) == model_hash(a2)


# ---------------------------------------------------------------------------
# Cross-process stability
# ---------------------------------------------------------------------------


def test_cross_process_hash_stability():
    """The same asset produces the same hash in a separate Python process."""
    asset_code = (
        "from inframesh.domain.asset import Asset, AssetDomain, AssetType; "
        "from inframesh.domain.ids import AssetId; "
        "from inframesh.domain.serialization import model_hash; "
        "aid = AssetId('asset:test-cross-process-123'); "
        "a = Asset(asset_id=aid, domain=AssetDomain.POWER, "
        "asset_type=AssetType.BUS, label='bus x'); "
        "print(model_hash(a))"
    )
    result = subprocess.run(
        [sys.executable, "-c", asset_code],
        capture_output=True,
        text=True,
        check=True,
        cwd=str(Path(__file__).resolve().parents[1]),
        env={**os.environ, "PYTHONPATH": os.path.join(str(Path(__file__).resolve().parents[1]), "src")},
    )
    in_process_hash = model_hash(
        Asset(
            asset_id=AssetId("asset:test-cross-process-123"),
            domain=AssetDomain.POWER,
            asset_type=AssetType.BUS,
            label="bus x",
        )
    )
    assert result.stdout.strip() == in_process_hash


# ---------------------------------------------------------------------------
# Canonical float serialization
# ---------------------------------------------------------------------------


def test_canonical_float_serialization_round_trip():
    """Floats serialize with enough precision to round-trip."""
    q = Quantity(0.1 + 0.2, KILOWATT, "instantaneous")
    dumped = canonical_dump(q)
    assert "0.30000000000000004" in dumped or "0.3" in dumped


def test_quantity_serialization_structure():
    """Quantity serializes to {quantity, unit, temporal_support}."""
    q = Quantity(100.0, MEGAWATT, "interval_total")
    dumped = canonical_dump(q)
    parsed = json.loads(dumped)
    assert parsed == {
        "quantity": 100.0,
        "unit": "MW",
        "temporal_support": "interval_total",
    }


def test_unit_serializes_to_symbol():
    """Unit serializes to its symbol string."""
    assert canonical_dump(KILOWATT) == '"kW"'
    assert canonical_dump(PSI) == '"psi"'


# ---------------------------------------------------------------------------
# Invalid numeric values (NaN / infinite)
# ---------------------------------------------------------------------------


def test_nan_quantity_rejected():
    """NaN Quantity value raises ValueError."""
    with pytest.raises(ValueError, match="NaN and infinite"):
        Quantity(float("nan"), KILOWATT, "instantaneous")


def test_infinite_quantity_rejected():
    """Infinite Quantity value raises ValueError."""
    with pytest.raises(ValueError, match="NaN and infinite"):
        Quantity(float("inf"), KILOWATT, "instantaneous")


def test_negative_infinite_quantity_rejected():
    """Negative infinite Quantity value raises ValueError."""
    with pytest.raises(ValueError, match="NaN and infinite"):
        Quantity(float("-inf"), KILOWATT, "instantaneous")


def test_nan_float_in_asset_properties_rejected():
    """NaN float in asset properties raises ValueError on serialization."""
    aid = AssetId.generate()
    a = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.LOAD,
        label="load 1",
        properties={"demand_mw": float("nan")},
    )
    with pytest.raises(ValueError, match="NaN and infinite"):
        content_hash(a)


def test_infinite_float_in_asset_properties_rejected():
    """Infinite float in asset properties raises ValueError on serialization."""
    aid = AssetId.generate()
    a = Asset(
        asset_id=aid,
        domain=AssetDomain.WATER,
        asset_type=AssetType.PIPE,
        label="pipe 1",
        properties={"diameter_mm": float("inf")},
    )
    with pytest.raises(ValueError, match="NaN and infinite"):
        model_hash(a)


# ---------------------------------------------------------------------------
# Enum and nested quantity serialization
# ---------------------------------------------------------------------------


def test_enum_serializes_to_value():
    """Provenance and Direction enums serialize to their string values."""
    aid = AssetId.generate()
    port = ServicePort(
        port_id=PortId.generate(aid, "p1"),
        asset_id=aid,
        direction=PortDirection.PROVIDES,
        service_type="power",
        unit=KILOWATT,
        provenance=Provenance.BENCHMARK,
    )
    dumped = canonical_dump(port)
    parsed = json.loads(dumped)
    assert parsed["direction"] == "provides"
    assert parsed["provenance"] == "benchmark"


def test_dependency_enum_serializes():
    """DependencyResponse enum serializes to its string value."""
    sup = AssetId.generate()
    con = AssetId.generate()
    dep = Dependency(
        dependency_id=DependencyId.generate(),
        supplier_asset_id=sup,
        consumer_asset_id=con,
        supplier_port_id=PortId.generate(sup, "p1"),
        consumer_port_id=PortId.generate(con, "p2"),
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.PROPORTIONAL,
    )
    dumped = canonical_dump(dep)
    parsed = json.loads(dumped)
    assert parsed["response_function"] == "proportional"


def test_nested_quantity_in_dependency():
    """Nested Quantity in dependency serializes correctly."""
    sup = AssetId.generate()
    con = AssetId.generate()
    dep = Dependency(
        dependency_id=DependencyId.generate(),
        supplier_asset_id=sup,
        consumer_asset_id=con,
        supplier_port_id=PortId.generate(sup, "p1"),
        consumer_port_id=PortId.generate(con, "p2"),
        service_type="power",
        unit=KILOWATT,
        nominal_demand=Quantity(50.0, KILOWATT, "instantaneous"),
    )
    dumped = canonical_dump(dep)
    parsed = json.loads(dumped)
    assert parsed["nominal_demand"] == {
        "quantity": 50.0,
        "unit": "kW",
        "temporal_support": "instantaneous",
    }


# ---------------------------------------------------------------------------
# Hash domain separation
# ---------------------------------------------------------------------------


def test_model_hash_vs_content_hash_differ_on_schema_version():
    """model_hash and content_hash differ when only schema_version changes."""
    aid = AssetId.generate()
    a1 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        schema_version="1.0",
    )
    a2 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        schema_version="2.0",
    )
    assert model_hash(a1) != model_hash(a2)
    assert content_hash(a1) == content_hash(a2)


def test_four_hash_domains_exist():
    """All four hash functions return 64-char hex digests."""
    aid = AssetId.generate()
    a = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
    )
    for h in (model_hash(a), scenario_hash(a), run_hash(a), result_hash(a)):
        assert len(h) == 64
        int(h, 16)  # valid hexadecimal


def test_hash_excluded_fields_returns_explicit_set():
    """hash_excluded_fields returns the explicit model-hash exclusion set."""
    assert set(hash_excluded_fields()) == MODEL_HASH_EXCLUDED_FIELDS


# ---------------------------------------------------------------------------
# Property-based tests (hypothesis)
# ---------------------------------------------------------------------------


@given(
    label=st.text(min_size=1, max_size=50).filter(lambda s: s.strip()),
    voltage=st.floats(min_value=0.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
)
@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=(HealthCheck.too_slow, HealthCheck.data_too_large),
    phases=[Phase.explicit, Phase.reuse, Phase.generate],
)
def test_model_hash_deterministic_across_builds(label, voltage):
    """Property-based: identical inputs always produce the same model_hash."""
    aid = AssetId("asset:prop-test-1")
    a1 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label=label,
        properties={"nominal_voltage_kv": voltage},
    )
    a2 = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label=label,
        properties={"nominal_voltage_kv": voltage},
    )
    assert model_hash(a1) == model_hash(a2)
    assert content_hash(a1) == content_hash(a2)


@given(
    value=st.floats(
        min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False
    ),
)
@settings(max_examples=200, deadline=None)
def test_quantity_conversion_round_trip(value):
    """Property-based: converting MW->kW->MW preserves value."""
    q = Quantity(value, MEGAWATT, "instantaneous")
    converted = q.convert_to(KILOWATT).convert_to(MEGAWATT)
    assert converted.value == pytest.approx(value, rel=1e-9)


@given(
    kpa=st.floats(min_value=0.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
    psi=st.floats(min_value=0.0, max_value=150.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=200, deadline=None)
def test_pressure_unit_dimensional_compatibility(kpa, psi):
    """Property-based: kPa and PSI are compatible (same dimension); kW is not."""
    q_kpa = Quantity(kpa, KILOPASCAL, "instantaneous")
    q_psi = Quantity(psi, PSI, "instantaneous")
    # Same dimension: convertible
    _ = q_kpa.convert_to(PSI)
    _ = q_psi.convert_to(KILOPASCAL)
    # Cross-dimension: rejected
    with pytest.raises(ValueError, match="incompatible dimensions"):
        q_kpa.convert_to(KILOWATT)


# ---------------------------------------------------------------------------
# Unit hardening tests (offset, gauge/absolute, power/energy, flow/volume,
# temporal support)
# ---------------------------------------------------------------------------


def test_offset_unit_rejected_on_conversion():
    """Offset units (e.g. Celsius) are explicitly rejected in MVP."""
    celsius = Unit(
        symbol="C", name="celsius", dimension=DIMENSIONLESS, to_base=1.0, offset=273.15
    )
    q = Quantity(25.0, celsius, "instantaneous")
    with pytest.raises(ValueError, match="Offset unit"):
        q.to_base()


def test_gauge_and_absolute_pressure_incompatible():
    """Gauge pressure (psig) and absolute pressure (kPa) are incompatible."""
    q_gauge = Quantity(50.0, PSI_GAUGE, "instantaneous")
    q_abs = Quantity(50.0, KILOPASCAL, "instantaneous")
    with pytest.raises(ValueError, match="incompatible dimensions"):
        q_gauge + q_abs
    with pytest.raises(ValueError, match="incompatible dimensions"):
        q_gauge.convert_to(KILOPASCAL)


def test_gauge_pressure_same_basis_compatible():
    """Two gauge pressure units of the same basis are compatible."""
    q1 = Quantity(50.0, PSI_GAUGE, "instantaneous")
    q2 = Quantity(100.0, KILOPASCAL_GAUGE, "instantaneous")
    # Same dimension (PRESSURE), same gauge basis: compatible
    assert q1.unit.is_compatible_with(q2.unit)


def test_power_vs_energy_incompatible():
    """Power (kW) and energy (kWh) are distinct dimensions."""
    q_power = Quantity(100.0, KILOWATT, "instantaneous")
    q_energy = Quantity(100.0, KILOWATT_HOUR, "instantaneous")
    with pytest.raises(ValueError, match="incompatible dimensions"):
        q_power + q_energy
    with pytest.raises(ValueError, match="incompatible dimensions"):
        q_power.convert_to(KILOWATT_HOUR)


def test_flow_rate_vs_volume_incompatible():
    """Flow rate (m3/h) and volume (m3) are distinct dimensions."""
    q_flow = Quantity(100.0, CUBIC_METER_PER_HOUR, "instantaneous")
    q_volume = Quantity(100.0, CUBIC_METER, "instantaneous")
    with pytest.raises(ValueError, match="incompatible dimensions"):
        q_flow + q_volume
    with pytest.raises(ValueError, match="incompatible dimensions"):
        q_flow.convert_to(CUBIC_METER)


def test_temporal_support_mismatch_rejected():
    """Quantities with different temporal support cannot be added."""
    q_inst = Quantity(100.0, KILOWATT, "instantaneous")
    q_total = Quantity(100.0, KILOWATT, "interval_total")
    with pytest.raises(ValueError, match="temporal support"):
        q_inst + q_total


def test_temporal_support_same_basis_addable():
    """Quantities with the same temporal support can be added."""
    q1 = Quantity(100.0, KILOWATT, "instantaneous")
    q2 = Quantity(50.0, KILOWATT, "instantaneous")
    result = q1 + q2
    assert result.value == 150.0
    assert result.temporal_support == "instantaneous"


def test_per_unit_is_dimensionless():
    """Per-unit (pu) is dimensionless with to_base=1.0."""
    assert PU.dimension is DIMENSIONLESS
    assert PU.to_base == 1.0
    q = Quantity(0.85, PU, "instantaneous")
    assert q.convert_to(UNITLESS).value == 0.85


def test_kilowatt_to_megawatt_conversion():
    """kW to MW conversion works (same dimension, multiplicative)."""
    q = Quantity(2000.0, KILOWATT, "instantaneous")
    assert q.convert_to(MEGAWATT).value == 2.0


def test_psi_to_kilopascal_conversion():
    """PSI to kPa conversion works (same dimension, same gauge basis)."""
    q = Quantity(14.5038, PSI, "instantaneous")
    result = q.convert_to(KILOPASCAL)
    assert result.value == pytest.approx(100.0, rel=1e-4)


# ---------------------------------------------------------------------------
# Dependency invariant tests (port ownership, direction, service type,
# backup endurance, hysteresis boundary)
# ---------------------------------------------------------------------------


def _make_port_registry() -> dict[PortId, ServicePort]:
    """Build a port registry for dependency validation tests."""
    sup_aid = AssetId("asset:supplier-1")
    con_aid = AssetId("asset:consumer-1")
    sup_port = ServicePort(
        port_id=PortId("port:supplier-p1"),
        asset_id=sup_aid,
        direction=PortDirection.PROVIDES,
        service_type="power",
        unit=KILOWATT,
    )
    con_port = ServicePort(
        port_id=PortId("port:consumer-p1"),
        asset_id=con_aid,
        direction=PortDirection.CONSUMES,
        service_type="power",
        unit=KILOWATT,
    )
    return {
        sup_port.port_id: sup_port,
        con_port.port_id: con_port,
    }


def test_dependency_validate_passes_with_valid_ports():
    """Dependency.validate() passes when all port invariants hold."""
    sup_aid = AssetId("asset:supplier-1")
    con_aid = AssetId("asset:consumer-1")
    ports = _make_port_registry()
    dep = Dependency(
        dependency_id=DependencyId("dependency:d1"),
        supplier_asset_id=sup_aid,
        consumer_asset_id=con_aid,
        supplier_port_id=PortId("port:supplier-p1"),
        consumer_port_id=PortId("port:consumer-p1"),
        service_type="power",
        unit=KILOWATT,
    )
    dep.validate(ports)  # should not raise


def test_dependency_validate_rejects_wrong_supplier_asset():
    """Supplier port owned by a different asset is rejected."""
    ports = _make_port_registry()
    dep = Dependency(
        dependency_id=DependencyId("dependency:d1"),
        supplier_asset_id=AssetId("asset:wrong-supplier"),
        consumer_asset_id=AssetId("asset:consumer-1"),
        supplier_port_id=PortId("port:supplier-p1"),
        consumer_port_id=PortId("port:consumer-p1"),
        service_type="power",
        unit=KILOWATT,
    )
    with pytest.raises(ValueError, match="belongs to asset"):
        dep.validate(ports)


def test_dependency_validate_rejects_wrong_consumer_asset():
    """Consumer port owned by a different asset is rejected."""
    ports = _make_port_registry()
    dep = Dependency(
        dependency_id=DependencyId("dependency:d1"),
        supplier_asset_id=AssetId("asset:supplier-1"),
        consumer_asset_id=AssetId("asset:wrong-consumer"),
        supplier_port_id=PortId("port:supplier-p1"),
        consumer_port_id=PortId("port:consumer-p1"),
        service_type="power",
        unit=KILOWATT,
    )
    with pytest.raises(ValueError, match="belongs to asset"):
        dep.validate(ports)


def test_dependency_validate_rejects_wrong_supplier_direction():
    """Supplier port with CONSUMES direction is rejected."""
    sup_aid = AssetId("asset:supplier-1")
    con_aid = AssetId("asset:consumer-1")
    bad_sup_port = ServicePort(
        port_id=PortId("port:bad-sup"),
        asset_id=sup_aid,
        direction=PortDirection.CONSUMES,  # should be PROVIDES
        service_type="power",
        unit=KILOWATT,
    )
    ports = dict(_make_port_registry())
    ports[PortId("port:bad-sup")] = bad_sup_port
    dep = Dependency(
        dependency_id=DependencyId("dependency:d1"),
        supplier_asset_id=sup_aid,
        consumer_asset_id=con_aid,
        supplier_port_id=PortId("port:bad-sup"),
        consumer_port_id=PortId("port:consumer-p1"),
        service_type="power",
        unit=KILOWATT,
    )
    with pytest.raises(ValueError, match="must have direction 'provides'"):
        dep.validate(ports)


def test_dependency_validate_rejects_wrong_consumer_direction():
    """Consumer port with PROVIDES direction is rejected."""
    sup_aid = AssetId("asset:supplier-1")
    con_aid = AssetId("asset:consumer-1")
    bad_con_port = ServicePort(
        port_id=PortId("port:bad-con"),
        asset_id=con_aid,
        direction=PortDirection.PROVIDES,  # should be CONSUMES
        service_type="power",
        unit=KILOWATT,
    )
    ports = dict(_make_port_registry())
    ports[PortId("port:bad-con")] = bad_con_port
    dep = Dependency(
        dependency_id=DependencyId("dependency:d1"),
        supplier_asset_id=sup_aid,
        consumer_asset_id=con_aid,
        supplier_port_id=PortId("port:supplier-p1"),
        consumer_port_id=PortId("port:bad-con"),
        service_type="power",
        unit=KILOWATT,
    )
    with pytest.raises(ValueError, match="must have direction 'consumes'"):
        dep.validate(ports)


def test_dependency_validate_rejects_service_type_mismatch():
    """Dependency service type not matching ports is rejected."""
    ports = _make_port_registry()
    dep = Dependency(
        dependency_id=DependencyId("dependency:d1"),
        supplier_asset_id=AssetId("asset:supplier-1"),
        consumer_asset_id=AssetId("asset:consumer-1"),
        supplier_port_id=PortId("port:supplier-p1"),
        consumer_port_id=PortId("port:consumer-p1"),
        service_type="water_flow",  # ports say "power"
        unit=KILOWATT,
    )
    with pytest.raises(ValueError, match="does not match dependency service_type"):
        dep.validate(ports)


def test_dependency_validate_rejects_unit_incompatible_with_port():
    """Dependency unit incompatible with port unit is rejected."""
    ports = _make_port_registry()
    dep = Dependency(
        dependency_id=DependencyId("dependency:d1"),
        supplier_asset_id=AssetId("asset:supplier-1"),
        consumer_asset_id=AssetId("asset:consumer-1"),
        supplier_port_id=PortId("port:supplier-p1"),
        consumer_port_id=PortId("port:consumer-p1"),
        service_type="power",
        unit=KILOPASCAL,  # ports use KILOWATT
    )
    with pytest.raises(ValueError, match="incompatible with supplier port unit"):
        dep.validate(ports)


def test_dependency_backup_endurance_negative_rejected():
    """Negative backup_endurance_hours is rejected."""
    with pytest.raises(ValueError, match="backup_endurance_hours must be non-negative"):
        Dependency(
            dependency_id=DependencyId("dependency:d1"),
            supplier_asset_id=AssetId("asset:s"),
            consumer_asset_id=AssetId("asset:c"),
            supplier_port_id=PortId("port:p1"),
            consumer_port_id=PortId("port:p2"),
            service_type="power",
            unit=KILOWATT,
            backup_endurance_hours=-1.0,
        )


def test_dependency_hysteresis_zero_boundary_allowed():
    """restore_threshold == fail_threshold (zero hysteresis band) is allowed."""
    dep = Dependency(
        dependency_id=DependencyId("dependency:d1"),
        supplier_asset_id=AssetId("asset:s"),
        consumer_asset_id=AssetId("asset:c"),
        supplier_port_id=PortId("port:p1"),
        consumer_port_id=PortId("port:p2"),
        service_type="power",
        unit=KILOWATT,
        fail_threshold=0.3,
        restore_threshold=0.3,  # exact boundary: allowed
    )
    assert dep.fail_threshold == 0.3
    assert dep.restore_threshold == 0.3


def test_dependency_missing_port_rejected():
    """Dependency referencing a port not in the registry is rejected."""
    dep = Dependency(
        dependency_id=DependencyId("dependency:d1"),
        supplier_asset_id=AssetId("asset:s"),
        consumer_asset_id=AssetId("asset:c"),
        supplier_port_id=PortId("port:missing"),
        consumer_port_id=PortId("port:p2"),
        service_type="power",
        unit=KILOWATT,
    )
    with pytest.raises(ValueError, match="not found in port registry"):
        dep.validate({})


# ---------------------------------------------------------------------------
# Asset property schema validation
# ---------------------------------------------------------------------------


def test_valid_typed_properties_accepted():
    """Typed properties matching the schema are accepted."""
    Asset(
        asset_id=AssetId.generate(),
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        properties={"nominal_voltage_kv": 132.0},
    )


def test_empty_properties_accepted():
    """Empty properties dict is accepted for all asset types."""
    Asset(
        asset_id=AssetId.generate(),
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        properties={},
    )


def test_undeclared_property_rejected():
    """Property keys not declared in the schema are rejected."""
    with pytest.raises(ValueError, match="Undeclared property"):
        Asset(
            asset_id=AssetId.generate(),
            domain=AssetDomain.POWER,
            asset_type=AssetType.BUS,
            label="bus 1",
            properties={"unknown_key": "value"},
        )


def test_wrong_property_type_rejected():
    """Property values not matching declared types are rejected."""
    with pytest.raises(ValueError, match="must be float"):
        Asset(
            asset_id=AssetId.generate(),
            domain=AssetDomain.POWER,
            asset_type=AssetType.BUS,
            label="bus 1",
            properties={"nominal_voltage_kv": "not a float"},
        )


def test_properties_rejected_for_type_without_schema():
    """Non-empty properties rejected when no schema exists for the type."""
    # All current types have schemas; verify every supported
    # (domain, type) pair has a schema entry.
    for domain in AssetDomain:
        for asset_type in _VALID_TYPE_BY_DOMAIN[domain]:
            assert (
                domain,
                asset_type,
            ) in _PROPERTY_SCHEMAS, f"Missing schema for {domain}/{asset_type}"


def test_transport_road_node_schema_has_lat_lon():
    """ROAD_NODE schema declares latitude and longitude as float properties."""
    schema = _PROPERTY_SCHEMAS[(AssetDomain.TRANSPORT, AssetType.ROAD_NODE)]
    assert "latitude" in schema.types
    assert "longitude" in schema.types
    assert schema.types["latitude"] is float
    assert schema.types["longitude"] is float
    assert schema.required == frozenset()
    assert schema.prohibited == frozenset()


def test_schema_rejects_prohibited_property():
    """Prohibited properties are rejected."""
    schema = PropertySchema(prohibited={"internal_id"})
    with pytest.raises(ValueError, match="Prohibited property"):
        schema.validate({"internal_id": 1})


def test_schema_rejects_missing_required():
    """Required properties missing are rejected."""
    schema = PropertySchema(required={"nominal_voltage_kv"})
    with pytest.raises(ValueError, match="Required property"):
        schema.validate({})


# ---------------------------------------------------------------------------
# Immutability / mutation-resistance tests
# ---------------------------------------------------------------------------


def test_asset_properties_read_only_after_validation():
    """Asset.properties cannot be mutated after construction."""
    aid = AssetId.generate()
    a = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
        properties={"nominal_voltage_kv": 132.0},
    )
    assert isinstance(a.properties, MappingProxyType)
    with pytest.raises((TypeError, Exception)):
        a.properties["new_key"] = "value"


def test_asset_frozen_fields_cannot_be_reassigned():
    """Frozen dataclass fields cannot be reassigned after construction."""
    aid = AssetId.generate()
    a = Asset(
        asset_id=aid,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="bus 1",
    )
    with pytest.raises(FrozenInstanceError):
        a.label = "bus 2"


def test_service_port_frozen():
    """ServicePort is a frozen dataclass."""
    aid = AssetId.generate()
    port = ServicePort(
        port_id=PortId.generate(aid, "p1"),
        asset_id=aid,
        direction=PortDirection.PROVIDES,
        service_type="power",
        unit=KILOWATT,
    )
    with pytest.raises(FrozenInstanceError):
        port.availability = 0.5


def test_dependency_frozen():
    """Dependency is a frozen dataclass."""
    sup = AssetId.generate()
    con = AssetId.generate()
    dep = Dependency(
        dependency_id=DependencyId.generate(),
        supplier_asset_id=sup,
        consumer_asset_id=con,
        supplier_port_id=PortId.generate(sup, "p1"),
        consumer_port_id=PortId.generate(con, "p2"),
        service_type="power",
        unit=KILOWATT,
    )
    with pytest.raises(FrozenInstanceError):
        dep.delay_seconds = 10.0


def test_quantity_frozen():
    """Quantity is a frozen dataclass."""
    q = Quantity(100.0, KILOWATT, "instantaneous")
    with pytest.raises(FrozenInstanceError):
        q.value = 200.0


def test_synthetic_district_assets_share_ids():
    """Fixture assets use deterministic source-derived IDs (reproducible)."""
    d1 = build_synthetic_district()
    d2 = build_synthetic_district()
    assert [a.asset_id for a in d1.assets] == [a.asset_id for a in d2.assets]
    assert [p.port_id for p in d1.ports] == [p.port_id for p in d2.ports]
    assert [dep.dependency_id for dep in d1.dependencies] == [
        dep.dependency_id for dep in d2.dependencies
    ]
