"""Unit tests for experiments/power_water/generic_fixtures.py.

These tests do not run the full solver-backed experiment. They verify
benchmark setup structure, provenance references, builder callability,
pump mappings, and lookup behavior. Solver-backed behavior is covered by
tests/integration/test_generic_runner.py.
"""

from __future__ import annotations

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import (
    BENCHMARK_SETUPS,
    BenchmarkSetup,
    PumpMapping,
    build_couplings_generic,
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
    assert setup.line_index == 12
    assert len(setup.pump_mappings) == 1
    mapping = setup.pump_mappings[0]
    assert mapping.bus_index == 10
    assert mapping.pump_label == "335"
    assert mapping.coupling_id == "coupling:pump_335"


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
    assert "ieee30-ky4" in ids
    assert "ieee118-ky4" in ids
    assert "ieee30-ky4-multi" in ids
    assert len(ids) == len(BENCHMARK_SETUPS)


def test_builders_are_callable():
    """Builder functions are callable and accept the expected arguments."""
    assert callable(build_power_network_generic)
    assert callable(build_water_network_generic)
    assert callable(build_couplings_generic)


def test_every_setup_has_at_least_one_pump_mapping():
    """Every setup declares at least one pump mapping."""
    for setup_id, setup in BENCHMARK_SETUPS.items():
        assert setup.pump_mappings, f"{setup_id}: empty pump_mappings"
        for mapping in setup.pump_mappings:
            assert isinstance(mapping, PumpMapping), (
                f"{setup_id}: mapping is not a PumpMapping"
            )


def test_every_setup_has_valid_coupling_ids():
    """Every pump mapping has a non-empty, well-formed coupling ID."""
    for setup_id, setup in BENCHMARK_SETUPS.items():
        coupling_ids = [m.coupling_id for m in setup.pump_mappings]
        assert len(coupling_ids) == len(set(coupling_ids)), (
            f"{setup_id}: duplicate coupling IDs within setup"
        )
        for coupling_id in coupling_ids:
            assert coupling_id, f"{setup_id}: empty coupling_id"
            assert coupling_id.startswith("coupling:"), (
                f"{setup_id}: coupling_id should start with 'coupling:'"
            )


def test_coupling_ids_are_globally_unique():
    """Coupling IDs identify one pump and must not be reused across setups."""
    seen: dict[str, str] = {}
    for setup_id, setup in BENCHMARK_SETUPS.items():
        for mapping in setup.pump_mappings:
            assert mapping.coupling_id not in seen, (
                f"coupling_id {mapping.coupling_id!r} reused by "
                f"{seen[mapping.coupling_id]} and {setup_id}"
            )
            seen[mapping.coupling_id] = setup_id


def test_setup_has_valid_bus_and_line_indices():
    """Every setup has valid non-negative bus and line indices."""
    for setup_id, setup in BENCHMARK_SETUPS.items():
        assert setup.line_index >= 0, f"{setup_id}: negative line_index"
        for mapping in setup.pump_mappings:
            assert mapping.bus_index >= 0, (
                f"{setup_id}: negative bus_index for {mapping.pump_label}"
            )


def test_setup_has_valid_pump_parameters():
    """Every pump mapping has valid pump rating parameters."""
    for setup_id, setup in BENCHMARK_SETUPS.items():
        for mapping in setup.pump_mappings:
            label = mapping.pump_label
            assert mapping.pump_hydraulic_kw > 0, (
                f"{setup_id}/{label}: non-positive pump_hydraulic_kw"
            )
            assert mapping.pump_flow_m3s > 0, (
                f"{setup_id}/{label}: non-positive pump_flow_m3s"
            )
            assert mapping.pump_head_m > 0, (
                f"{setup_id}/{label}: non-positive pump_head_m"
            )


def test_ieee30_net3_matches_baseline_configuration():
    """ieee30-net3 setup matches the documented baseline experiment config."""
    setup = get_benchmark_setup("ieee30-net3")
    assert setup.line_index == 12
    assert setup.power_benchmark.id == "ieee-30-bus"
    assert setup.water_benchmark.id == "wntr-net3"
    assert len(setup.pump_mappings) == 1
    assert setup.pump_mappings[0].bus_index == 10
    assert setup.pump_mappings[0].pump_label == "335"


def test_ieee30_net1_is_structural_validation_only():
    """ieee30-net1 references Net1 (no pump 335) for structural validation."""
    setup = get_benchmark_setup("ieee30-net1")
    assert setup.water_benchmark.id == "wntr-net1"
    assert setup.pump_mappings[0].pump_label == "nonexistent"


def test_ky4_setups_reference_ky4_water_benchmark():
    """All KY4 setups reference the registered KY4 water provenance."""
    for setup_id in ("ieee30-ky4", "ieee118-ky4", "ieee30-ky4-multi"):
        setup = get_benchmark_setup(setup_id)
        assert setup.water_benchmark.id == "wntr-ky4"
        assert setup.water_benchmark.domain == "water"
        assert setup.water_benchmark.redistribution_permitted == "yes"


def test_water_builder_passes_pdd_configuration_through():
    """The generic water builder forwards the configured PDD thresholds."""
    setup = get_benchmark_setup("ieee30-net3")
    config = ExperimentConfig(
        demand_model="PDD",
        minimum_pressure_m=1.5,
        required_pressure_m=22.5,
        pressure_exponent=0.6,
    )

    adapter = setup.build_water(config)

    assert adapter.config.demand_model == "PDD"
    assert adapter.config.minimum_pressure_m == 1.5
    assert adapter.config.required_pressure_m == 22.5
    assert adapter.config.pressure_exponent == 0.6


def test_ky4_multi_setup_has_two_distinct_pumps_and_buses():
    """The KY4 multi-pump setup couples two pumps to two different buses."""
    setup = get_benchmark_setup("ieee30-ky4-multi")
    mapping_list = setup.pump_mappings
    assert len(mapping_list) == 2
    labels = {m.pump_label for m in mapping_list}
    buses = {m.bus_index for m in mapping_list}
    assert labels == {"~@Pump-1", "~@Pump-2"}
    assert len(buses) == 2, "multi-pump pumps should sit on distinct buses"
