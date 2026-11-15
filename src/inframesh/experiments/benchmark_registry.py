"""Benchmark registry with provenance and licensing metadata.

Defines the benchmark networks available for cross-domain simulation
experiments. Each entry records the original source, license, version,
and intended role so that benchmark selection is reproducible and
provenance is preserved.

No dataset files are committed to the repository. Benchmark networks are
loaded at runtime from installed solver packages (pandapower, WNTR) or
from user-supplied paths.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BenchmarkProvenance:
    """Provenance and licensing metadata for one benchmark network.

    Attributes:
        id: stable benchmark identifier.
        name: human-readable name.
        domain: ``power``, ``water``, or ``transport``.
        source: original publisher or package.
        canonical_url: authoritative source link.
        version: software/package version at adoption.
        license: license applying to the benchmark data.
        license_notes: conditions, attribution, share-alike obligations.
        redistribution_permitted: whether redistributing the dataset is
            permitted (yes/no/unclear).
        commercial_use_permitted: whether commercial use is permitted.
        role: intended experimental role (e.g. "power network",
            "water network").
        limitations: known limitations and assumptions.
        research_use_only: whether the benchmark is restricted to
            research/educational use.
    """

    id: str
    name: str
    domain: str
    source: str
    canonical_url: str
    version: str
    license: str
    license_notes: str
    redistribution_permitted: str
    commercial_use_permitted: str
    role: str
    limitations: str
    research_use_only: bool = False


# ---------------------------------------------------------------------------
# Electrical benchmarks (pandapower built-in test cases)
# ---------------------------------------------------------------------------

IEEE_14_BUS = BenchmarkProvenance(
    id="ieee-14-bus",
    name="IEEE 14-bus",
    domain="power",
    source="pandapower (IEEE test case data)",
    canonical_url="https://pandapower.readthedocs.io/",
    version="pandapower 3.5.6",
    license="BSD 3-clause (pandapower software); IEEE case data for research use",
    license_notes=(
        "pandapower is BSD 3-clause. The IEEE test case data is included "
        "in pandapower for research/educational use. Verify current license "
        "terms before public redistribution or commercial use."
    ),
    redistribution_permitted="unclear",
    commercial_use_permitted="unclear",
    role="power network",
    limitations=(
        "Small 14-bus system; line ratings may be placeholder values "
        "(e.g. max_i_ka = 99999.0), so thermal loading is not physically "
        "meaningful without updated ratings."
    ),
)

IEEE_30_BUS = BenchmarkProvenance(
    id="ieee-30-bus",
    name="IEEE 30-bus",
    domain="power",
    source="pandapower (IEEE test case data)",
    canonical_url="https://pandapower.readthedocs.io/",
    version="pandapower 3.5.6",
    license="BSD 3-clause (pandapower software); IEEE case data for research use",
    license_notes=(
        "pandapower is BSD 3-clause. The IEEE test case data is included "
        "in pandapower for research/educational use. Verify current license "
        "terms before public redistribution or commercial use."
    ),
    redistribution_permitted="unclear",
    commercial_use_permitted="unclear",
    role="power network",
    limitations=(
        "Baseline feasibility fixture; uncalibrated feasibility fixture, "
        "not a model of any real city's infrastructure. Line max_i_ka "
        "placeholder values mean thermal loading is not physically "
        "meaningful without updated ratings."
    ),
)

IEEE_118_BUS = BenchmarkProvenance(
    id="ieee-118-bus",
    name="IEEE 118-bus",
    domain="power",
    source="pandapower (IEEE test case data)",
    canonical_url="https://pandapower.readthedocs.io/",
    version="pandapower 3.5.6",
    license="BSD 3-clause (pandapower software); IEEE case data for research use",
    license_notes=(
        "pandapower is BSD 3-clause. The IEEE test case data is included "
        "in pandapower for research/educational use. Verify current license "
        "terms before public redistribution or commercial use."
    ),
    redistribution_permitted="unclear",
    commercial_use_permitted="unclear",
    role="power network",
    limitations=(
        "Larger 118-bus system; longer solver runtime. Line rating "
        "placeholders may limit thermal-loading assessment."
    ),
)

# ---------------------------------------------------------------------------
# Water benchmarks (WNTR / EPANET example networks)
# ---------------------------------------------------------------------------

NET3 = BenchmarkProvenance(
    id="wntr-net3",
    name="WNTR Net3",
    domain="water",
    source="US EPA EPANET / WNTR example network",
    canonical_url="https://github.com/USEPA/WNTR",
    version="WNTR 1.5.0",
    license="EPANET software public domain (EPA); WNTR repository MIT",
    license_notes=(
        "EPA describes EPANET software as public domain; the WNTR Python "
        "toolkit is MIT licensed. Individual .inp example files should be "
        "reviewed separately. Net3.inp is bundled with WNTR and loaded at "
        "runtime; it is not copied into the repository."
    ),
    redistribution_permitted="yes",
    commercial_use_permitted="yes",
    role="water network",
    limitations=(
        "Small test network (97 nodes, 117 pipes, 2 pumps); "
        "uncalibrated feasibility fixture, not a model of any real city's "
        "water system."
    ),
)

NET1 = BenchmarkProvenance(
    id="wntr-net1",
    name="WNTR Net1",
    domain="water",
    source="US EPA EPANET / WNTR example network",
    canonical_url="https://github.com/USEPA/WNTR",
    version="WNTR 1.5.0",
    license="EPANET software public domain (EPA); WNTR repository MIT",
    license_notes=(
        "EPA describes EPANET software as public domain; the WNTR Python "
        "toolkit is MIT licensed. Net1.inp is bundled with WNTR and loaded "
        "at runtime; it is not copied into the repository."
    ),
    redistribution_permitted="yes",
    commercial_use_permitted="yes",
    role="water network",
    limitations=(
        "Very small example network (13 junctions, 1 reservoir); intended "
        "for chlorine decay modelling, not extended-period hydraulics. "
        "Limited pump/tank configuration restricts coupling scenarios."
    ),
)

NET2 = BenchmarkProvenance(
    id="wntr-net2",
    name="WNTR Net2",
    domain="water",
    source="US EPA EPANET / WNTR example network",
    canonical_url="https://github.com/USEPA/WNTR",
    version="WNTR 1.5.0",
    license="EPANET software public domain (EPA); WNTR repository MIT",
    license_notes=(
        "EPA describes EPANET software as public domain; the WNTR Python "
        "toolkit is MIT licensed. Net2.inp is bundled with WNTR and loaded "
        "at runtime; it is not copied into the repository."
    ),
    redistribution_permitted="yes",
    commercial_use_permitted="yes",
    role="water network",
    limitations=(
        "Small example network; limited pump/tank configuration may "
        "restrict coupling scenarios compared to Net3."
    ),
)

NET6 = BenchmarkProvenance(
    id="wntr-net6",
    name="WNTR Net6",
    domain="water",
    source="US EPA EPANET / WNTR example network",
    canonical_url="https://github.com/USEPA/WNTR",
    version="WNTR 1.5.0",
    license="EPANET software public domain (EPA); WNTR repository MIT",
    license_notes=(
        "EPA describes EPANET software as public domain; the WNTR Python "
        "toolkit is MIT licensed. Net6.inp is bundled with WNTR and loaded "
        "at runtime; it is not copied into the repository."
    ),
    redistribution_permitted="yes",
    commercial_use_permitted="yes",
    role="water network",
    limitations=(
        "Larger example network (3323 junctions, 61 pumps); longer solver "
        "runtime than Net3. Suitable for scale experiments but slower."
    ),
)

KY4 = BenchmarkProvenance(
    id="wntr-ky4",
    name="WNTR KY4",
    domain="water",
    source="US EPA EPANET / WNTR example network (Kentucky)",
    canonical_url="https://github.com/USEPA/WNTR",
    version="WNTR 1.5.0",
    license="EPANET software public domain (EPA); WNTR repository MIT",
    license_notes=(
        "EPA describes EPANET software as public domain; the WNTR Python "
        "toolkit is MIT licensed. ky4.inp is bundled with WNTR and loaded "
        "at runtime; it is not copied into the repository."
    ),
    redistribution_permitted="yes",
    commercial_use_permitted="yes",
    role="water network",
    limitations=(
        "Medium-size network (959 junctions, 2 pumps); pump '~@Pump-1' "
        "starts closed and '~@Pump-2' starts open. Suitable for multi-pump "
        "coupling experiments."
    ),
)

# ---------------------------------------------------------------------------
# Benchmark registry
# ---------------------------------------------------------------------------

BENCHMARKS: dict[str, BenchmarkProvenance] = {
    b.id: b
    for b in (
        IEEE_14_BUS,
        IEEE_30_BUS,
        IEEE_118_BUS,
        NET3,
        NET1,
        NET2,
        NET6,
        KY4,
    )
}


def get_benchmark(benchmark_id: str) -> BenchmarkProvenance:
    """Return the benchmark provenance record for ``benchmark_id``.

    Raises:
        KeyError: if the benchmark id is not registered.
    """
    if benchmark_id not in BENCHMARKS:
        raise KeyError(
            f"Unknown benchmark '{benchmark_id}'. Registered: "
            f"{sorted(BENCHMARKS)}"
        )
    return BENCHMARKS[benchmark_id]


def list_benchmarks(domain: str | None = None) -> list[BenchmarkProvenance]:
    """List all registered benchmarks, optionally filtered by domain."""
    if domain is None:
        return list(BENCHMARKS.values())
    return [b for b in BENCHMARKS.values() if b.domain == domain]


def assert_license_approved(benchmark_id: str) -> None:
    """Assert that a benchmark is licensed for redistribution/use.

    Raises:
        PermissionError: if redistribution or commercial use is not clearly
            permitted.
    """
    b = get_benchmark(benchmark_id)
    if b.redistribution_permitted not in ("yes",):
        raise PermissionError(
            f"Benchmark '{benchmark_id}' redistribution is "
            f"'{b.redistribution_permitted}'. License review and user "
            f"approval required before integration: {b.license_notes}"
        )
