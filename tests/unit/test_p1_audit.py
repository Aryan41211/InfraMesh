"""Programmatic verification of claims in P1_IMPLEMENTATION_REPORT.md.

These tests audit the P1 canonical model implementation independently of
the P1 test suite (tests/test_domain.py). They assert what the report
promises about imports, test counts, fixture composition, content hashing
and DAG acyclicity, and fail if the code diverges from the report.

Notes:
* The report §2.10 says the synthetic fixture has "transport: 3 nodes/2
  segments"; domain/fixtures.py implements 2 road nodes and 1 road
  segment. These tests assert what the CODE actually builds; the
  discrepancy is recorded as finding F-1 in governance/audit/p1_verification.md.
* Every dependency in the fixture is explicitly ASSUMED (report §2.10);
  the fixture docstring also mentions a third "road closure -> crew travel"
  dependency that is not implemented (finding F-1).
"""

from __future__ import annotations

import ast
import pathlib

import pytest

from inframesh.domain.asset import AssetDomain, AssetType
from inframesh.domain.dependency import Dependency
from inframesh.domain.fixtures import build_synthetic_district
from inframesh.domain.graph import DependencyGraph
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.provenance import Provenance
from inframesh.domain.units import KILOWATT, KILOPASCAL, MEGAWATT, Quantity

DOMAIN_DIR = pathlib.Path("src/inframesh/domain")
TEST_DOMAIN_PATH = pathlib.Path("tests/unit/test_domain.py")

FORBIDDEN_IMPORTS = ("fastapi", "pandapower", "wntr", "networkx")


# ---------------------------------------------------------------------------
# P1 report §1: domain/ is solver-independent (no FastAPI/pandapower/WNTR/NetworkX)
# ---------------------------------------------------------------------------


def _module_top_level_imports(module_path: pathlib.Path) -> list[str]:
    """Return top-level imported module names for one Python file."""
    imports: list[str] = []
    tree = ast.parse(module_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
    return imports


def test_domain_has_no_forbidden_solver_imports():
    """P1 report §1: domain/ must import nothing from FastAPI/pandapower/WNTR/NetworkX."""
    for module in sorted(DOMAIN_DIR.glob("*.py")):
        imports = _module_top_level_imports(module)
        for forbidden in FORBIDDEN_IMPORTS:
            hits = [
                imp
                for imp in imports
                if imp == forbidden or imp.startswith(forbidden + ".")
            ]
            assert not hits, (
                f"{module.name} imports forbidden solver {hits!r}; "
                "P1 domain must stay solver-independent"
            )


# ---------------------------------------------------------------------------
# P1 report §4: tests/test_domain.py has 22 tests, all passing
# ---------------------------------------------------------------------------


def test_domain_test_suite_has_22_tests():
    """P1 report §4: the P1 test suite contains exactly 22 tests."""
    tree = ast.parse(TEST_DOMAIN_PATH.read_text(encoding="utf-8"))
    test_count = sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    )
    assert test_count == 22


# ---------------------------------------------------------------------------
# P1 report §2.10 / §3: synthetic fixture composition and invariants
# ---------------------------------------------------------------------------


def _count_assets_by_domain_type(district) -> dict[tuple[str, str], int]:
    counts: dict[tuple[str, str], int] = {}
    for asset in district.assets:
        key = (asset.domain.value, asset.asset_type.value)
        counts[key] = counts.get(key, 0) + 1
    return counts


def test_synthetic_district_composition():
    """P1 report §2.10/§3: deterministic synthetic district composition (from code)."""
    d = build_synthetic_district()
    counts = _count_assets_by_domain_type(d)

    # Power: 2 buses, 1 line, 1 generator, 1 load (report §2.10 says 2 loads;
    # code implements 1 load — recorded as finding F-1)
    assert counts.get((AssetDomain.POWER.value, AssetType.BUS.value), 0) == 2
    assert counts.get((AssetDomain.POWER.value, AssetType.LINE.value), 0) == 1
    assert counts.get((AssetDomain.POWER.value, AssetType.TRANSFORMER.value), 0) == 0
    assert counts.get((AssetDomain.POWER.value, AssetType.GENERATOR.value), 0) == 1
    assert counts.get((AssetDomain.POWER.value, AssetType.LOAD.value), 0) == 1

    # Water: 1 reservoir, 1 tank, 2 junctions, 2 pipes, 1 pump
    assert counts.get((AssetDomain.WATER.value, AssetType.RESERVOIR.value), 0) == 1
    assert counts.get((AssetDomain.WATER.value, AssetType.TANK.value), 0) == 1
    assert counts.get((AssetDomain.WATER.value, AssetType.JUNCTION.value), 0) == 2
    assert counts.get((AssetDomain.WATER.value, AssetType.PIPE.value), 0) == 2
    assert counts.get((AssetDomain.WATER.value, AssetType.PUMP.value), 0) == 1

    # Transport: 2 road nodes, 1 road segment (report §2.10 says 3/2; see F-1)
    assert counts.get((AssetDomain.TRANSPORT.value, AssetType.ROAD_NODE.value), 0) == 2
    assert counts.get((AssetDomain.TRANSPORT.value, AssetType.ROAD_SEGMENT.value), 0) == 1

    # Facilities: 1 hospital, 1 depot
    assert counts.get((AssetDomain.FACILITY.value, AssetType.FACILITY.value), 0) == 1
    assert counts.get((AssetDomain.FACILITY.value, AssetType.DEPOT.value), 0) == 1

    assert len(d.assets) == 17  # 5 power + 7 water + 3 transport + 2 facilities
    assert len(d.ports) == 4
    assert len(d.dependencies) == 2

    # All fixture assets are synthetic input fixtures (not model outputs).
    assert all(a.provenance == Provenance.SYNTHETIC for a in d.assets)
    # All fixture dependencies are explicitly assumed.
    assert all(dep.is_assumed for dep in d.dependencies)
    assert all(dep.provenance == Provenance.ASSUMED for dep in d.dependencies)

    # No road-closure dependency is modelled (future P5/P6 concern).
    service_types = {dep.service_type for dep in d.dependencies}
    assert "road_accessibility" not in service_types
    assert "road_closure" not in service_types

    assert d.topology.node_count() == 6  # 2 power buses + 2 water junctions + 2 road nodes
    assert d.topology.edge_count() == 3  # 1 power feeder + 1 water pipe + 1 road segment


def test_synthetic_district_content_hash_is_stable_sha256():
    """P1 report §2.10: bundle has a stable SHA-256 content hash across rebuilds."""
    d1 = build_synthetic_district()
    d2 = build_synthetic_district()
    assert d1.content_hash == d2.content_hash
    assert len(d1.content_hash) == 64
    int(d1.content_hash, 16)  # valid hexadecimal


def test_synthetic_district_dependencies_satisfy_hysteresis():
    """P1 report §2.5: restore threshold >= fail threshold (hysteresis)."""
    for dep in build_synthetic_district().dependencies:
        if dep.fail_threshold is not None and dep.restore_threshold is not None:
            assert dep.restore_threshold >= dep.fail_threshold


def test_synthetic_district_dependency_graph_is_dag():
    """P1 report §2.8 / ADR-006: fixture dependency graph is acyclic and ordered supplier-before-consumer."""
    d = build_synthetic_district()
    g = DependencyGraph()
    for dep in d.dependencies:
        g.add_edge(
            dep.supplier_asset_id.value,
            dep.consumer_asset_id.value,
            dep.dependency_id.value,
        )
    assert g.has_cycle() is False
    order = g.topological_order()
    assert len(order) == 3
    # bus_a -> pump_ab -> junction_b must appear in that order
    dep_power_pump = d.dependencies[0]
    dep_pump_water = d.dependencies[1]
    assert (
        order.index(dep_power_pump.supplier_asset_id.value)
        < order.index(dep_power_pump.consumer_asset_id.value)
    )
    assert (
        order.index(dep_pump_water.supplier_asset_id.value)
        < order.index(dep_pump_water.consumer_asset_id.value)
    )
    assert dep_power_pump.consumer_asset_id == dep_pump_water.supplier_asset_id


# ---------------------------------------------------------------------------
# P1 report §2.6: units — explicit conversion, dimensional rejection
# ---------------------------------------------------------------------------


def test_unit_conversion_megawatt_to_kilowatt():
    q = Quantity(2.0, MEGAWATT, "instantaneous")
    assert q.convert_to(KILOWATT).value == 2000.0


def test_incompatible_unit_conversion_rejected():
    q = Quantity(100.0, KILOWATT, "instantaneous")
    with pytest.raises(ValueError, match="incompatible dimensions"):
        q.convert_to(KILOPASCAL)


def test_incompatible_unit_addition_rejected():
    q1 = Quantity(100.0, KILOWATT, "instantaneous")
    q2 = Quantity(50.0, KILOPASCAL, "instantaneous")
    with pytest.raises(ValueError, match="incompatible dimensions"):
        q1 + q2


def test_dependency_hysteresis_rejects_restore_below_fail():
    """P1 report §2.5: restore_threshold < fail_threshold must raise."""
    supplier = AssetId.generate()
    consumer = AssetId.generate()
    with pytest.raises(ValueError, match="restore_threshold must be >="):
        Dependency(
            dependency_id=DependencyId.generate(),
            supplier_asset_id=supplier,
            consumer_asset_id=consumer,
            supplier_port_id=PortId.generate(supplier, "p1"),
            consumer_port_id=PortId.generate(consumer, "p2"),
            service_type="power",
            unit=KILOWATT,
            fail_threshold=0.8,
            restore_threshold=0.2,
        )
