"""Solver-backed integration tests for multi-pump failure scenarios.

Runs the actual coupled pandapower + WNTR simulation for one single-pump
and one multi-pump setup. Asserts that direct water-side pump outages are
applied, change the manifest, and (for a long enough outage) degrade water
service, while the intact power network keeps power service at 1.0.

Skipped when pandapower or WNTR is not installed.
"""

from __future__ import annotations

import pytest

try:  # optional solver dependencies
    import pandapower as pp  # noqa: F401
    import wntr  # noqa: F401
    SOLVERS_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only without solvers
    SOLVERS_AVAILABLE = False

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import get_benchmark_setup
from inframesh.experiments.power_water.multi_pump import (
    PumpOutage,
    ScenarioSpec,
    run_scenario,
)

pytestmark = [
    pytest.mark.solver,
    pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required"),
    pytest.mark.subprocess_isolated(timeout=600),
]


def test_direct_pump_outage_degrades_water_service_net3():
    """A 12 h direct outage of Net3 pump 335 reduces water service."""
    setup = get_benchmark_setup("ieee30-net3")
    config = ExperimentConfig(
        horizon_seconds=24 * 3600,
        outage_time_seconds=6 * 3600,
        repair_time_seconds=18 * 3600,
        seed=42,
    )
    control = run_scenario(
        setup,
        config,
        ScenarioSpec(
            scenario_id="control",
            description="all pumps operational",
            is_control=True,
        ),
    )
    outage = run_scenario(
        setup,
        config,
        ScenarioSpec(
            scenario_id="pump-outage",
            description="pump 335 unavailable",
            pump_outages=(PumpOutage("335", 6 * 3600, 18 * 3600),),
        ),
    )

    # The power network is intact in both runs, so power service is full.
    assert control.power.mean_availability == pytest.approx(1.0)
    assert outage.power.mean_availability == pytest.approx(1.0)

    # The control run never loses the pump, so water service stays high.
    assert control.water.resilience_score >= 0.99
    # The outage run loses the pump for 12 h and degrades water service.
    assert outage.water.resilience_score < control.water.resilience_score
    assert outage.water.mean_availability < control.water.mean_availability

    # One disruption + one repair event were added.
    assert outage.events_processed == control.events_processed + 2
    assert outage.manifest_hash != control.manifest_hash


def test_multi_pump_outage_events_are_applied_on_ky4():
    """Simultaneous outages of both KY4 pumps are applied as water events.

    KY4 has four tanks that buffer short outages at these demand levels,
    so this test asserts event wiring and short-horizon invariance rather
    than service degradation (which requires a longer outage).
    """
    setup = get_benchmark_setup("ieee30-ky4-multi")
    config = ExperimentConfig(
        horizon_seconds=6 * 3600,
        outage_time_seconds=2 * 3600,
        repair_time_seconds=4 * 3600,
        seed=42,
    )
    control = run_scenario(
        setup,
        config,
        ScenarioSpec(
            scenario_id="control",
            description="all pumps operational",
            is_control=True,
        ),
    )
    both_out = run_scenario(
        setup,
        config,
        ScenarioSpec(
            scenario_id="both-out",
            description="both KY4 pumps unavailable",
            pump_outages=(
                PumpOutage("~@Pump-1", 2 * 3600, 4 * 3600),
                PumpOutage("~@Pump-2", 2 * 3600, 4 * 3600),
            ),
        ),
    )

    # Two pumps x (disruption + repair) = four extra events.
    assert both_out.events_processed == control.events_processed + 4
    assert both_out.manifest_hash != control.manifest_hash
    # Short outage is absorbed by tank storage at this demand level.
    assert control.water.resilience_score == pytest.approx(1.0, abs=1e-3)
    assert both_out.water.resilience_score == pytest.approx(1.0, abs=1e-3)
