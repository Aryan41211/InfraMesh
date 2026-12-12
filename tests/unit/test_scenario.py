"""Tests for scenarios/ module: scenario specification and runner.

Tests verify:
* Scenario creation and hashing
* Scenario event ordering
* Isolated vs coupled run comparison
* Deterministic scenario execution
"""

from __future__ import annotations

from typing import Optional

from unittest.mock import patch

from inframesh.adapters.base import AdapterResult, AdapterStatus
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import PortDirection, ServicePort
from inframesh.domain.provenance import Provenance
from inframesh.domain.units import KILOWATT

from inframesh.scenarios.runner import ComparisonResult, ScenarioRunner
from inframesh.scenarios.scenario import Scenario, ScenarioEvent, EventType, ScenarioRun


class SimpleAdapter:
    """Simple adapter for scenario testing."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.status = AdapterStatus.NOT_READY
        self._last_result: Optional[AdapterResult] = None
        self.build_count = 0
        self.validate_count = 0

    def is_ready(self) -> bool:
        return self.status in (AdapterStatus.READY, AdapterStatus.VALIDATED)

    def build(self, solver_input=None) -> AdapterResult:
        self.build_count += 1
        self.status = AdapterStatus.READY
        self._last_result = AdapterResult(
            status=AdapterStatus.READY,
            ports=[
                ServicePort(
                    port_id=PortId("port:a"),
                    asset_id=AssetId("asset:a"),
                    direction=PortDirection.PROVIDES,
                    service_type="power",
                    unit=KILOWATT,
                ),
                ServicePort(
                    port_id=PortId("port:b"),
                    asset_id=AssetId("asset:b"),
                    direction=PortDirection.CONSUMES,
                    service_type="power",
                    unit=KILOWATT,
                ),
            ],
        )
        return self._last_result

    def validate(self) -> bool:
        self.validate_count += 1
        self.status = AdapterStatus.VALIDATED
        return True

    @property
    def solver_name(self) -> str:
        return f"mock-{self.name}"

    @property
    def domain(self):
        from inframesh.domain.asset import AssetDomain
        return AssetDomain.POWER

    def last_result(self):
        return self._last_result

    def config_hash(self):
        return "mock-hash"


# ---------------------------------------------------------------------------
# Scenario tests
# ---------------------------------------------------------------------------


def test_scenario_creation():
    """Create a scenario with events."""
    scenario = Scenario(
        scenario_id="scenario:test",
        version="1.0",
        title="Test power disruption",
        description="A power supply disruption at t=300s",
        horizon_seconds=3600.0,
        macro_step_seconds=300.0,
        seed=42,
    )

    event = ScenarioEvent(
        event_id="evt:1",
        simulation_time=300.0,
        event_type=EventType.POWER_DISRUPTION,
        target_asset_id="asset:gen_a",
        provenance=Provenance.ASSUMED,
    )
    scenario.events.append(event)

    assert scenario.scenario_id == "scenario:test"
    assert scenario.version == "1.0"
    assert len(scenario.events) == 1
    assert scenario.events[0].simulation_time == 300.0


def test_scenario_hash_deterministic():
    """Same scenario produces same hash."""
    s1 = Scenario(
        scenario_id="scenario:hash",
        version="1.0",
        title="Test",
        description="Test scenario",
    )
    s2 = Scenario(
        scenario_id="scenario:hash",
        version="1.0",
        title="Test",
        description="Test scenario",
    )
    assert s1.scenario_hash() == s2.scenario_hash()


def test_scenario_hash_changes_with_events():
    """Different events produce different hashes."""
    s1 = Scenario(
        scenario_id="scenario:hash",
        version="1.0",
        title="Test",
        description="Test scenario",
    )
    s2 = Scenario(
        scenario_id="scenario:hash",
        version="1.0",
        title="Test",
        description="Test scenario",
    )
    event = ScenarioEvent(
        event_id="evt:1",
        simulation_time=300.0,
        event_type=EventType.POWER_DISRUPTION,
        target_asset_id="asset:gen_a",
    )
    s2.events.append(event)
    assert s1.scenario_hash() != s2.scenario_hash()


# ---------------------------------------------------------------------------
# Scenario runner tests
# ---------------------------------------------------------------------------


def test_runner_register_scenario_and_adapter():
    """Register a scenario and adapter with the runner."""
    runner = ScenarioRunner()
    scenario = Scenario(
        scenario_id="scenario:runner",
        version="1.0",
        title="Test",
        description="Test",
    )
    adapter = SimpleAdapter("power")

    runner.register_scenario(scenario)
    runner.register_adapter("power", adapter)

    assert "scenario:runner" in runner.scenarios
    assert "power" in runner.adapters


def test_runner_run_isolated():
    """Run a scenario in isolated mode."""
    runner = ScenarioRunner()
    scenario = Scenario(
        scenario_id="scenario:iso",
        version="1.0",
        title="Test",
        description="Test",
        horizon_seconds=600.0,
        macro_step_seconds=300.0,
        seed=42,
    )
    runner.register_scenario(scenario)

    adapter = SimpleAdapter("power")
    adapter.build()
    adapter.validate()
    runner.register_adapter("power", adapter)

    with patch(
        "inframesh.scenarios.runner.register_run"
    ), patch(
        "inframesh.scenarios.runner.start_run"
    ), patch(
        "inframesh.scenarios.runner.complete_run"
    ), patch(
        "inframesh.scenarios.runner.fail_run"
    ):
        run = runner.run_isolated("scenario:iso")

    assert run.run_mode == "isolated"
    assert run.scenario_id == "scenario:iso"
    assert run.run_hash is not None
    assert len(run.run_hash) == 64


def test_runner_run_coupled():
    """Run a scenario in coupled mode with dependencies."""
    runner = ScenarioRunner()
    scenario = Scenario(
        scenario_id="scenario:coupled",
        version="1.0",
        title="Test",
        description="Test",
        horizon_seconds=600.0,
        macro_step_seconds=300.0,
        seed=42,
    )
    runner.register_scenario(scenario)

    adapter = SimpleAdapter("power")
    adapter.build()
    adapter.validate()
    runner.register_adapter("power", adapter)

    # Add a dependency
    dep = Dependency(
        dependency_id=DependencyId("dep:1"),
        supplier_asset_id=AssetId("asset:a"),
        consumer_asset_id=AssetId("asset:b"),
        supplier_port_id=PortId("port:a"),
        consumer_port_id=PortId("port:b"),
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.PROPORTIONAL,
    )
    runner.add_dependency(dep)

    with patch(
        "inframesh.scenarios.runner.register_run"
    ), patch(
        "inframesh.scenarios.runner.start_run"
    ), patch(
        "inframesh.scenarios.runner.complete_run"
    ), patch(
        "inframesh.scenarios.runner.fail_run"
    ):
        run = runner.run_coupled("scenario:coupled")

    assert run.run_mode == "coupled"
    assert run.scenario_id == "scenario:coupled"
    assert run.run_hash is not None


def test_runner_compare_isolated_vs_coupled():
    """Compare isolated and coupled runs for the same scenario."""
    runner = ScenarioRunner()
    scenario = Scenario(
        scenario_id="scenario:compare",
        version="1.0",
        title="Test comparison",
        description="Compare isolated vs coupled",
        horizon_seconds=600.0,
        macro_step_seconds=300.0,
        seed=42,
    )
    runner.register_scenario(scenario)

    adapter = SimpleAdapter("power")
    adapter.build()
    adapter.validate()
    runner.register_adapter("power", adapter)

    with patch(
        "inframesh.scenarios.runner.register_run"
    ), patch(
        "inframesh.scenarios.runner.start_run"
    ), patch(
        "inframesh.scenarios.runner.complete_run"
    ), patch(
        "inframesh.scenarios.runner.fail_run"
    ):
        result = runner.compare("scenario:compare")

    assert isinstance(result, ComparisonResult)
    assert result.scenario_id == "scenario:compare"
    assert result.isolated_run.run_mode == "isolated"
    assert result.coupled_run.run_mode == "coupled"
    assert result.total_additional_deficit >= 0.0


def test_runner_deterministic_comparison():
    """Same scenario produces same comparison result."""
    def make_runner():
        r = ScenarioRunner()
        s = Scenario(
            scenario_id="scenario:det",
            version="1.0",
            title="Test",
            description="Test",
            horizon_seconds=600.0,
            macro_step_seconds=300.0,
            seed=42,
        )
        r.register_scenario(s)
        a = SimpleAdapter("power")
        a.build()
        a.validate()
        r.register_adapter("power", a)
        return r

    with patch(
        "inframesh.scenarios.runner.register_run"
    ), patch(
        "inframesh.scenarios.runner.start_run"
    ), patch(
        "inframesh.scenarios.runner.complete_run"
    ), patch(
        "inframesh.scenarios.runner.fail_run"
    ):
        r1 = make_runner()
        r2 = make_runner()

        c1 = r1.compare("scenario:det")
        c2 = r2.compare("scenario:det")

    assert c1.isolated_run.run_hash == c2.isolated_run.run_hash
    assert c1.coupled_run.run_hash == c2.coupled_run.run_hash
    assert c1.total_additional_deficit == c2.total_additional_deficit


# ---------------------------------------------------------------------------
# ComparisonResult tests
# ---------------------------------------------------------------------------


def test_comparison_result_additional_deficit():
    """Additional deficit quantifies extra loss from coupling."""
    isolated = ScenarioRun(
        run_id="run:scenario:isolated:test",
        scenario_id="scenario:test",
        scenario_version="1.0",
        run_mode="isolated",
        simulation_end_time=3600.0,
        port_availabilities={"port:p1": 1.0, "port:p2": 0.8},
        service_deficits={"port:p1": 0.0, "port:p2": 0.2},
        t90_seconds=None,
        cumulative_deficit=0.2,
        events_processed=10,
        run_hash="hash1",
    )
    coupled = ScenarioRun(
        run_id="run:scenario:coupled:test",
        scenario_id="scenario:test",
        scenario_version="1.0",
        run_mode="coupled",
        simulation_end_time=3600.0,
        port_availabilities={"port:p1": 0.9, "port:p2": 0.5},
        service_deficits={"port:p1": 0.1, "port:p2": 0.5},
        t90_seconds=None,
        cumulative_deficit=0.6,
        events_processed=10,
        run_hash="hash2",
    )

    result = ComparisonResult(
        scenario_id="scenario:test",
        isolated_run=isolated,
        coupled_run=coupled,
        additional_deficit={"port:p1": 0.1, "port:p2": 0.3},
        total_additional_deficit=0.4,
        t90_isolated=None,
        t90_coupled=None,
        t90_difference=None,
    )

    assert result.total_additional_deficit == 0.4
    assert result.additional_deficit["port:p1"] == 0.1
    assert result.additional_deficit["port:p2"] == 0.3
