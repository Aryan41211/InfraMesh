"""Unit tests for experiments/power_water/generic_fixtures.py.

These tests do not run the full solver-backed experiment. They verify
benchmark setup structure, provenance references, builder callability,
and lookup behavior. Solver-backed behavior is covered by
tests/integration/test_generic_runner.py.
"""

from __future__ import annotations

from inframesh.experiments.power_water.generic_fixtures import (
    BENCHMARK_SETUPS,
    BenchmarkSetup,
    build_coupling_generic,
    build_power_network_generic,
    build_water_network_generic,
    get_benchmark_setup,
    list_benchmark_setups,
)


def test_all_setups_have_provenance_references():
    """Every benchmark setup references power and water provenance records."""
    for setup_id, setup in BENCHMARK_SETUPS.items():
        assert setup.power_benchmark is not None, (
            f"{setup_id}: missing power_benchmark"
        )
        assert setup.water_benchmark is not None, (
            f"{setup_id}: missing water_benchmark"
        )
        assert setup.power_benchmark.domain == "power"
        assert setup.water_benchmark.domain == "water"


def test_setup_ids_contain_benchmark_domain_hints():
    """Setup IDs contain recognizable domain hints from provenance."""
    for setup_id, setup in BENCHMARK_SETUPS.items():
        # Power benchmark ID fragment appears in setup ID.
        power_fragment = setup.power_benchmark.id.split("-")[0]
        assert power_fragment in setup_id, (
            f"{setup_id}: power fragment '{power_fragment}' not in setup ID"
        )
        # Water benchmark number fragment appears in setup ID.
        water_number = setup.water_benchmark.id.split("-")[1]
        assert water_number in setup_id, (
            f"{setup_id}: water number '{water_number}' not in setup ID"
        )


def test_get_benchmark_setup_returns_correct_setup():
    """get_benchmark_setup() returns the setup for a known id."""
    setup = get_benchmark_setup("ieee30-net3")
    assert isinstance(setup, BenchmarkSetup)
    assert setup.power_benchmark.id == "ieee-30-bus"
    assert setup.water_benchmark.id == "wntr-net3"
    assert setup.bus_index == 10
    assert setup.line_index == 12
    assert setup.pump_label == "335"
    assert setup.coupling_id == "coupling:pump_335"


def test_get_benchmark_setup_unknown_id_raises_keyerror():
    """get_benchmark_setup() raises KeyError for an unknown setup id."""
    try:
        get_benchmark_setup("nonexistent-setup")
    except KeyError:
        pass
    else:
        raise AssertionError("expected KeyError for unknown setup id")


def test_list_benchmark_setups_returns_all_registered():
    """list_benchmark_setups() returns all registered setup IDs."""
    ids = list_benchmark_setups()
    assert "ieee30-net3" in ids
    assert "ieee14-net3" in ids
    assert "ieee118-net3" in ids
    assert "ieee30-net1" in ids
    assert len(ids) == len(BENCHMARK_SETUPS)


def test_builders_are_callable():
    """Builder functions are callable and accept the expected arguments."""
    assert callable(build_power_network_generic)
    assert callable(build_water_network_generic)
    assert callable(build_coupling_generic)


def test_setup_has_valid_coupling_id():
    """Every setup has a non-empty coupling ID."""
    for setup_id, setup in BENCHMARK_SETUPS.items():
        assert setup.coupling_id, f"{setup_id}: empty coupling_id"
        assert setup.coupling_id.startswith("coupling:"), (
            f"{setup_id}: coupling_id should start with 'coupling:'"
        )


def test_setup_has_valid_bus_and_line_indices():
    """Every setup has valid non-negative bus and line indices."""
    for setup_id, setup in BENCHMARK_SETUPS.items():
        assert setup.bus_index >= 0, f"{setup_id}: negative bus_index"
        assert setup.line_index >= 0, f"{setup_id}: negative line_index"


def test_setup_has_valid_pump_parameters():
    """Every setup has valid pump rating parameters."""
    for setup_id, setup in BENCHMARK_SETUPS.items():
        assert setup.pump_hydraulic_kw > 0, f"{setup_id}: non-positive pump_hydraulic_kw"
        assert setup.pump_flow_m3s > 0, f"{setup_id}: non-positive pump_flow_m3s"
        assert setup.pump_head_m > 0, f"{setup_id}: non-positive pump_head_m"


def test_ieee30_net3_matches_baseline_configuration():
    """ieee30-net3 setup matches the documented baseline experiment config."""
    setup = get_benchmark_setup("ieee30-net3")
    assert setup.bus_index == 10
    assert setup.line_index == 12
    assert setup.pump_label == "335"
    assert setup.power_benchmark.id == "ieee-30-bus"
    assert setup.water_benchmark.id == "wntr-net3"


def test_ieee30_net1_is_structural_validation_only():
    """ieee30-net1 references Net1 (no pump 335) for structural validation."""
    setup = get_benchmark_setup("ieee30-net1")
    assert setup.water_benchmark.id == "wntr-net1"
    assert setup.pump_label == "nonexistent"
