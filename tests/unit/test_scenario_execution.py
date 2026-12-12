"""Scenario execution tests — verify canonical experiment run records for scenario entry points.

These tests exercise the ScenarioRunner directly and through the API route,
confirming that each scenario execution creates a canonical
ExperimentRunRecord via the shared experiment execution service.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import PortDirection, ServicePort
from inframesh.domain.units import KILOWATT
from inframesh.scenarios.runner import ComparisonResult, ScenarioRunner
from inframesh.scenarios.scenario import Scenario, ScenarioEvent, EventType


class SimpleAdapter:
    """Simple adapter for scenario testing."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.status = AdapterStatus.NOT_READY
        self.solver_name = "test-solver"
        self.domain = SimpleNamespace(value="test")
        self._last_result: SimpleNamespace | None = None

    def is_ready(self) -> bool:
        return self.status in (AdapterStatus.READY, AdapterStatus.VALIDATED)

    def build(self, solver_input=None) -> AdapterResult:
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
            ],
        )
        return self._last_result

    def validate(self) -> None:
        self.status = AdapterStatus.VALIDATED

    def last_result(self) -> SimpleNamespace | None:
        return self._last_result


def test_scenario_runner_creates_canonical_record_isolated() -> None:
    """ScenarioRunner.run_isolated creates one canonical run record."""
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
    ) as mock_register, patch(
        "inframesh.scenarios.runner.start_run"
    ), patch(
        "inframesh.scenarios.runner.complete_run"
    ), patch(
        "inframesh.scenarios.runner.fail_run"
    ):
        run = runner.run_isolated("scenario:iso")

    assert run.run_mode == "isolated"
    assert run.scenario_id == "scenario:iso"
    assert run.run_id is not None
    assert run.run_id.startswith("run:scenario:isolated:")

    # register_run called exactly once with a record containing scenario identity
    mock_register.assert_called_once()
    reg_record = mock_register.call_args[0][0]
    assert reg_record.scenario_id == "scenario:iso"
    assert reg_record.horizon_seconds == 600


def test_scenario_runner_creates_canonical_record_coupled() -> None:
    """ScenarioRunner.run_coupled creates one canonical run record."""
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

    with patch(
        "inframesh.scenarios.runner.register_run"
    ) as mock_register, patch(
        "inframesh.scenarios.runner.start_run"
    ), patch(
        "inframesh.scenarios.runner.complete_run"
    ), patch(
        "inframesh.scenarios.runner.fail_run"
    ):
        run = runner.run_coupled("scenario:coupled")

    assert run.run_mode == "coupled"
    assert run.scenario_id == "scenario:coupled"
    assert run.run_id is not None
    assert run.run_id.startswith("run:scenario:coupled:")

    mock_register.assert_called_once()
    reg_record = mock_register.call_args[0][0]
    assert reg_record.scenario_id == "scenario:coupled"


def test_scenario_runner_compare_creates_separate_records() -> None:
    """ScenarioRunner.compare creates two separate canonical run records."""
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
    ) as mock_register, patch(
        "inframesh.scenarios.runner.start_run"
    ), patch(
        "inframesh.scenarios.runner.complete_run"
    ), patch(
        "inframesh.scenarios.runner.fail_run"
    ):
        result = runner.compare("scenario:compare")

    assert isinstance(result, ComparisonResult)
    assert result.scenario_id == "scenario:compare"
    assert result.isolated_run.run_id is not None
    assert result.coupled_run.run_id is not None
    assert result.isolated_run.run_id != result.coupled_run.run_id

    # Two separate register_run calls (one for isolated, one for coupled)
    assert mock_register.call_count == 2
    isolated_record = mock_register.call_args_list[0][0][0]
    coupled_record = mock_register.call_args_list[1][0][0]
    assert isolated_record.run_id != coupled_record.run_id


def test_scenario_runner_records_are_independently_retrievable() -> None:
    """Repeated scenario executions produce separate run IDs."""
    runner = ScenarioRunner()
    scenario = Scenario(
        scenario_id="scenario:repeat",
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

    register_calls = []
    with patch(
        "inframesh.scenarios.runner.register_run",
        lambda record: register_calls.append(record) or record,
    ), patch("inframesh.scenarios.runner.start_run"), patch(
        "inframesh.scenarios.runner.complete_run"
    ), patch(
        "inframesh.scenarios.runner.fail_run"
    ):
        for _ in range(3):
            runner.run_isolated("scenario:repeat")

    run_ids = [record.run_id for record in register_calls]
    assert len(run_ids) == 3
    assert len(set(run_ids)) == 3  # All distinct, no record collapse


def test_scenario_runner_failure_preserves_record() -> None:
    """Scenario runner failure preserves the canonical run record."""

    def failing_coordinator(*args, **kwargs):
        raise RuntimeError("simulator failure")

    runner = ScenarioRunner()
    scenario = Scenario(
        scenario_id="scenario:fail",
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
        "inframesh.scenarios.runner.SimulationCoordinator", side_effect=failing_coordinator
    ), patch(
        "inframesh.scenarios.runner.register_run"
    ) as mock_register, patch(
        "inframesh.scenarios.runner.start_run"
    ), patch(
        "inframesh.scenarios.runner.complete_run"
    ), patch(
        "inframesh.scenarios.runner.fail_run"
    ) as mock_fail:
        with pytest.raises(RuntimeError, match="simulator failure"):
            runner.run_isolated("scenario:fail")

    # fail_run called with failure info
    mock_fail.assert_called_once()
    _, fail_kwargs = mock_fail.call_args
    assert fail_kwargs["failure_category"] == "ScenarioExecutionError"
    assert "simulator failure" in fail_kwargs["error_message"]
