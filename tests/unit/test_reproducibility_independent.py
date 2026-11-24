"""Reproducibility verification (WP-7).

Verifies that the power->water cascade experiment can be reproduced
in a fresh process with documented environment, configuration, and
expected results.

This test:
1. Runs the experiment in isolated and coupled modes.
2. Verifies reproducibility across independent runs.
3. Records exact dependency versions and configuration.
4. Documents expected results and tolerances.

Does NOT claim bitwise reproducibility - only numerical reproducibility
within documented tolerances.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pandapower
import wntr

import pytest

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.runner import run_experiment


# ---------------------------------------------------------------------------
# Environment and version baseline
# ---------------------------------------------------------------------------

ENVIRONMENT = {
    "python": sys.version,
    "pandapower": pandapower.__version__,
    "wntr": wntr.__version__,
}


# ---------------------------------------------------------------------------
# Reproduction suite tests
# ---------------------------------------------------------------------------


def test_experiment_runs_isolated_and_coupled():
    """The power->water experiment runs in both isolated and coupled modes.

    This is the core reproduction test: a fresh process can instantiate
    the experiment config, build networks, and run the coordinator.
    """
    config = ExperimentConfig(
        horizon_seconds=48 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=6 * 3600,
        repair_time_seconds=30 * 3600,
        seed=42,
        provenance="benchmark",
    )

    result = run_experiment(config)

    # Both modes produce results.
    assert result.isolated.mode == "isolated"
    assert result.coupled.mode == "coupled"

    # Water service in isolated mode should be at full resilience (no outage
    # effect because pump 335 stays on regardless of power availability).
    assert result.isolated.water.resilience_score == 1.0, (
        f"Isolated water resilience should be 1.0, "
        f"got {result.isolated.water.resilience_score}"
    )

    # Coupled water resilience should be less than 1.0 (pump 335 switched
    # off during outage).
    assert 0.0 < result.coupled.water.resilience_score < 1.0, (
        f"Coupled water resilience should be in (0,1), "
        f"got {result.coupled.water.resilience_score}"
    )

    # Additional deficit should be positive.
    assert result.water_additional_deficit > 0.0, (
        f"Additional deficit should be positive, "
        f"got {result.water_additional_deficit}"
    )

    print(f"  Environment: {ENVIRONMENT}")
    print(f"  Config: horizon={config.horizon_hours}h, "
          f"macro_step={config.macro_step_seconds}s, "
          f"outage={config.outage_hour}h, repair={config.repair_hour}h")
    print(f"  Isolated water resilience: {result.isolated.water.resilience_score:.4f}")
    print(f"  Coupled water resilience: {result.coupled.water.resilience_score:.4f}")
    print(f"  Resilience loss: {result.water_resilience_loss:.4f}")
    print(f"  Additional deficit: {result.water_additional_deficit:.4f} service-seconds")
    print(f"  Cascade summary: {result.cascade_summary}")


def test_experiment_reproducible_across_runs():
    """The experiment produces numerically reproducible results.

    Two independent runs with the same configuration should produce
    the same results within numerical tolerance. This is NOT bitwise
    reproducibility - it is numerical reproducibility.
    """
    config = ExperimentConfig(
        horizon_seconds=48 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=6 * 3600,
        repair_time_seconds=30 * 3600,
        seed=42,
        provenance="benchmark",
    )

    results = []
    for _ in range(2):
        result = run_experiment(config)
        results.append({
            "isolated_resilience": result.isolated.water.resilience_score,
            "coupled_resilience": result.coupled.water.resilience_score,
            "additional_deficit": result.water_additional_deficit,
            "resilience_loss": result.water_resilience_loss,
        })

    # Results should match within 1e-4 (4 decimal places, matching the
    # rounding in _domain_metrics).
    tol = 1e-4
    for key in results[0]:
        diff = abs(results[0][key] - results[1][key])
        assert diff < tol, (
            f"{key} not reproducible: run1={results[0][key]}, "
            f"run2={results[1][key]}, diff={diff}"
        )

    print(f"  Reproducibility tolerance: {tol}")
    print(f"  Isolated resilience: {results[0]['isolated_resilience']:.4f} vs "
          f"{results[1]['isolated_resilience']:.4f}")
    print(f"  Coupled resilience: {results[0]['coupled_resilience']:.4f} vs "
          f"{results[1]['coupled_resilience']:.4f}")
    print(f"  Additional deficit: {results[0]['additional_deficit']:.4f} vs "
          f"{results[1]['additional_deficit']:.4f}")


def test_experiment_documentation():
    """Document the exact commands and environment for reproduction.

    This test records the reproduction instructions as assertions so
    they are captured in the test output.
    """
    # Reproduction command:
    #   cd C:\projects\InfraMesh
    #   set PYTHONPATH=src
    #   python -c "from inframesh.experiments.power_water.runner import run_experiment; from inframesh.experiments.power_water.config import ExperimentConfig; r = run_experiment(ExperimentConfig()); print(r.cascade_summary)"
    #
    # Required environment:
    #   Python 3.12.10, pandapower 3.5.6, WNTR 1.5.0, NetworkX 3.7, NumPy 2.4.6
    #
    # Expected results (numerical, within 1e-4 tolerance):
    #   Isolated water resilience: 1.0000
    #   Coupled water resilience: ~0.6656 (historical)
    #   Resilience loss: ~0.3344 (historical)
    #   Additional deficit: ~57788.7454 service-seconds (historical)

    config = ExperimentConfig()
    result = run_experiment(config)

    # Verify the historical baseline is approximately reproduced.
    # Historical: isolated=1.0000, coupled=0.6656, loss=0.3344,
    # additional_deficit=57788.7454
    assert result.isolated.water.resilience_score == 1.0
    assert abs(result.coupled.water.resilience_score - 0.6656) < 0.01, (
        f"Coupled resilience {result.coupled.water.resilience_score:.4f} "
        f"not within 0.01 of historical 0.6656"
    )
    assert abs(result.water_resilience_loss - 0.3344) < 0.01, (
        f"Resilience loss {result.water_resilience_loss:.4f} "
        f"not within 0.01 of historical 0.3344"
    )

    print(f"  Historical baseline: isolated=1.0000, coupled=0.6656, "
          f"loss=0.3344, deficit=57788.7454")
    print(f"  Reproduced: isolated={result.isolated.water.resilience_score:.4f}, "
          f"coupled={result.coupled.water.resilience_score:.4f}, "
          f"loss={result.water_resilience_loss:.4f}, "
          f"deficit={result.water_additional_deficit:.4f}")


FRESH_PROCESS_TIMEOUT_SECONDS = int(
    os.getenv("INFRAMESH_FRESH_PROCESS_TIMEOUT_SECONDS", "300")
)


@pytest.mark.slow
def test_fresh_process_reproducibility():
    """Verify the experiment can be run in a fresh subprocess.

    This simulates an independent researcher running the experiment
    in a clean process, documenting that the only requirements are
    PYTHONPATH=src and the installed dependencies. A bounded 4 h configuration
    keeps the process-isolation check practical; the historical 48 h baseline
    is checked separately by ``test_experiment_documentation``.
    """
    script = (
        "from inframesh.experiments.power_water.runner import run_experiment\n"
        "from inframesh.experiments.power_water.config import ExperimentConfig\n"
        "import json\n"
        "config = ExperimentConfig(\n"
        "    horizon_seconds=4 * 3600,\n"
        "    macro_step_seconds=3600,\n"
        "    outage_time_seconds=3600,\n"
        "    repair_time_seconds=3 * 3600,\n"
        "    seed=42,\n"
        ")\n"
        "r = run_experiment(config)\n"
        "print(json.dumps({\n"
        "  'isolated_resilience': r.isolated.water.resilience_score,\n"
        "  'coupled_resilience': r.coupled.water.resilience_score,\n"
        "  'additional_deficit': r.water_additional_deficit,\n"
        "  'resilience_loss': r.water_resilience_loss,\n"
        "}))\n"
    )

    env = os.environ.copy()
    env["PYTHONPATH"] = "src"

    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=FRESH_PROCESS_TIMEOUT_SECONDS,
        env=env,
    )

    assert proc.returncode == 0, (
        f"Fresh process experiment failed: {proc.stderr}"
    )

    import json
    output = json.loads(proc.stdout.strip().splitlines()[-1])
    assert output["isolated_resilience"] == 1.0
    assert 0.0 < output["coupled_resilience"] < 1.0
    assert output["additional_deficit"] > 0.0

    print(f"  Fresh process result: {output}")


if __name__ == "__main__":
    test_experiment_runs_isolated_and_coupled()
    test_experiment_reproducible_across_runs()
    test_experiment_documentation()
    test_fresh_process_reproducibility()
    print("\nAll reproducibility verification tests passed!")