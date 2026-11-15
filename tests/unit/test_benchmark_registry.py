"""Unit tests for experiments/benchmark_registry.py.

These tests do not require solvers (pandapower, WNTR). They verify the
benchmark registry structure, provenance metadata, license fields, and
lookup behavior.
"""

from __future__ import annotations

from inframesh.experiments.benchmark_registry import (
    BenchmarkProvenance,
    BENCHMARKS,
    get_benchmark,
    list_benchmarks,
)


def test_registry_has_power_and_water_benchmarks():
    """The registry contains at least one power and one water benchmark."""
    power = [b for b in BENCHMARKS.values() if b.domain == "power"]
    water = [b for b in BENCHMARKS.values() if b.domain == "water"]
    assert len(power) >= 1
    assert len(water) >= 1


def test_benchmark_provenance_has_required_fields():
    """Every benchmark provenance record has all required fields populated."""
    for b in BENCHMARKS.values():
        assert b.id
        assert b.name
        assert b.domain in ("power", "water", "transport")
        assert b.source
        assert b.canonical_url
        assert b.version
        assert b.license
        assert b.license_notes
        assert b.redistribution_permitted
        assert b.commercial_use_permitted
        assert b.role
        assert b.limitations


def test_get_benchmark_returns_correct_record():
    """get_benchmark() returns the provenance record for a known id."""
    b = get_benchmark("ieee-30-bus")
    assert b.id == "ieee-30-bus"
    assert b.name == "IEEE 30-bus"
    assert b.domain == "power"
    assert b.source == "pandapower (IEEE test case data)"


def test_get_benchmark_unknown_id_raises_keyerror():
    """get_benchmark() raises KeyError for an unknown benchmark id."""
    try:
        get_benchmark("nonexistent-benchmark")
    except KeyError:
        pass
    else:
        raise AssertionError("expected KeyError for unknown benchmark id")


def test_list_benchmarks_domain_filter():
    """list_benchmarks(domain=...) returns only benchmarks of that domain."""
    power = list_benchmarks("power")
    water = list_benchmarks("water")
    assert all(b.domain == "power" for b in power)
    assert all(b.domain == "water" for b in water)
    assert len(power) + len(water) == len(BENCHMARKS)


def test_ieee_benchmarks_are_power_domain():
    """IEEE 14/30/118-bus are all power-domain benchmarks."""
    for bid in ("ieee-14-bus", "ieee-30-bus", "ieee-118-bus"):
        b = get_benchmark(bid)
        assert b.domain == "power"


def test_wntr_benchmarks_are_water_domain():
    """WNTR Net1/2/3/6 are all water-domain benchmarks."""
    for bid in ("wntr-net1", "wntr-net2", "wntr-net3", "wntr-net6"):
        b = get_benchmark(bid)
        assert b.domain == "water"


def test_benchmark_ids_are_unique():
    """All benchmark IDs in the registry are unique."""
    ids = [b.id for b in BENCHMARKS.values()]
    assert len(ids) == len(set(ids))


def test_license_fields_documented():
    """Every benchmark documents its license and redistribution terms."""
    for b in BENCHMARKS.values():
        assert b.license
        assert b.license_notes
        assert b.redistribution_permitted in ("yes", "no", "unclear")
        assert b.commercial_use_permitted in ("yes", "no", "unclear")
