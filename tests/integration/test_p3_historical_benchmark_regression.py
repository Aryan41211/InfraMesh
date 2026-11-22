"""Read-only regression guard for historical benchmark artifacts.

Prompt 3 must not regenerate research outputs. These tests only read the
preserved artifacts and assert that their bytes and quoted metrics remain
stable. They create no solver artifacts and write only to paths supplied by
pytest when a temporary copy is required.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUTS = PROJECT_ROOT / "outputs"

HISTORICAL_HASHES = {
    "phase2/phase2_results.json": (
        "8CCFA483FCED35E96E09BC09FCF042EF7A2EFE13F17A28456DE81EA5A7F9D9B2"
    ),
    "phase3/bounded_ky4.json": (
        "8362B6800DF865510D93C246E9873FA4A0A8ADAB7F7324966CBBDE878384C3D5"
    ),
    "phase3/bounded_net3.json": (
        "73BA7ECAE6557FFEEA68A8A158DBEFCCCF4E6A863FCD043454607F8055AC8887"
    ),
    "phase3/mc_net3.json": (
        "4427C8BA7FD4B37AFAB8194F697A2C5041F17EBBA2A1FF6142572F726F96E50C"
    ),
    "power_water/experiment_report.json": (
        "20C7864FBF97350D2999464C4BF38AB15E88714791A4E740E0F8547634ED0DF6"
    ),
}


def _artifact(relative_path: str) -> Path:
    path = OUTPUTS / relative_path
    if not path.is_file():
        pytest.skip(f"historical artifact is not available locally: {path}")
    return path


def _read_json(relative_path: str) -> dict:
    with _artifact(relative_path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


@pytest.mark.parametrize("relative_path,expected_hash", HISTORICAL_HASHES.items())
def test_historical_artifact_bytes_are_preserved(
    relative_path: str, expected_hash: str
) -> None:
    """Prompt 3 must not silently rewrite a historical research output."""
    assert _sha256(_artifact(relative_path)) == expected_hash


def test_documented_power_water_metrics_are_preserved() -> None:
    """The published coupled-Net3 result remains the historical value."""
    report = _read_json("power_water/experiment_report.json")

    coupled = report["coupled"]
    comparison = report["comparison"]
    assert coupled["water_mean_service"] == pytest.approx(0.6656, abs=1e-9)
    assert coupled["water_resilience"] == pytest.approx(0.6656, abs=1e-9)
    assert coupled["water_cumulative_deficit"] == pytest.approx(
        57788.7454, abs=1e-4
    )
    assert comparison["water_resilience_loss"] == pytest.approx(
        0.3344, abs=1e-9
    )
    assert comparison["water_additional_deficit"] == pytest.approx(
        57788.7454, abs=1e-4
    )


def test_phase3_monte_carlo_summary_is_preserved() -> None:
    """The Net3 Monte Carlo mean and interval remain unchanged."""
    report = _read_json("phase3/mc_net3.json")
    metric = report["summary"]["metrics"]["water_resilience_score"]

    assert report["summary"]["successes"] == 20
    assert metric["n"] == 20
    assert metric["mean"] == pytest.approx(0.7736, abs=1e-4)
    assert metric["ci95_low"] == pytest.approx(0.6995, abs=1e-4)
    assert metric["ci95_high"] == pytest.approx(0.8476, abs=1e-4)


def test_scipy_provenance_discrepancy_is_documented() -> None:
    """The pre-existing SciPy version mismatch is preserved, not hidden."""
    phase2 = _read_json("phase2/phase2_results.json")
    phase3 = _read_json("phase3/mc_net3.json")
    robustness = (
        PROJECT_ROOT / "docs" / "research" / "robustness_sensitivity.md"
    ).read_text(encoding="utf-8")
    addendum = (
        PROJECT_ROOT
        / "docs"
        / "research"
        / "prompt3_simulation_safety_addendum.md"
    ).read_text(encoding="utf-8")

    assert phase2["packages"]["scipy"] == "1.17.1"
    assert phase3["packages"]["scipy"] == "1.18.1"
    assert "1.17.1" in robustness
    assert "1.17.1" in addendum
    assert "1.18.1" in addendum
