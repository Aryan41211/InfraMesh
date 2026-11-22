"""Tests for scenario event scheduling through the coordinator clock."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus, BaseAdapter
from inframesh.domain.asset import AssetDomain
from inframesh.domain.provenance import Provenance
from inframesh.scenarios.runner import ScenarioRunner
from inframesh.scenarios.scenario import EventType, Scenario, ScenarioEvent


class EventAdapter(BaseAdapter):
    """Minimal adapter that records scenario event dispatches."""

    def __init__(self) -> None:
        super().__init__()
        self.status = AdapterStatus.VALIDATED
        self.supports_stepping = False
        self._last_result = AdapterResult(status=AdapterStatus.VALIDATED)
        self.events: list[tuple[str, float, str | None]] = []

    @property
    def solver_name(self) -> str:
        return "scenario-event-solver"

    @property
    def domain(self) -> AssetDomain:
        return AssetDomain.POWER

    def _build_impl(self, solver_input: Any = None) -> AdapterResult:
        return AdapterResult(status=AdapterStatus.VALIDATED)

    def handle_event(self, event: Any) -> None:
        self.events.append(
            (event.event_id, event.simulation_time, event.scenario_id)
        )

    def last_result(self) -> AdapterResult:
        return self._last_result


def _scenario(*, event_type: EventType = EventType.POWER_DISRUPTION) -> Scenario:
    return Scenario(
        scenario_id="scenario:events",
        version="1.0",
        title="Scheduled events",
        description="Scenario events must follow the coordinator clock",
        horizon_seconds=600.0,
        macro_step_seconds=300.0,
        seed=3,
        events=[
            ScenarioEvent(
                event_id="scenario:disruption",
                simulation_time=150.0,
                event_type=event_type,
                target_asset_id="asset:line-1",
                parameters={"element_type": "line", "element_key": "0"},
                provenance=Provenance.ASSUMED,
            ),
            ScenarioEvent(
                event_id="scenario:repair",
                simulation_time=450.0,
                event_type=EventType.REPAIR_COMPLETE,
                target_asset_id="asset:line-1",
                parameters={"element_type": "line", "element_key": "0"},
                provenance=Provenance.ASSUMED,
            ),
        ],
    )


def _runner(scenario: Scenario) -> tuple[ScenarioRunner, EventAdapter]:
    runner = ScenarioRunner()
    runner.register_scenario(scenario)
    adapter = EventAdapter()
    runner.register_adapter("power", adapter)
    return runner, adapter


def test_runner_schedules_scenario_events_in_isolated_mode() -> None:
    runner, adapter = _runner(_scenario())

    run = runner.run_isolated("scenario:events")

    assert adapter.events == [
        ("scenario:disruption", 150.0, "scenario:events"),
        ("scenario:repair", 450.0, "scenario:events"),
    ]
    assert run.events_processed == 6


def test_runner_schedules_scenario_events_in_coupled_mode() -> None:
    runner, adapter = _runner(_scenario())

    runner.run_coupled("scenario:events")

    assert [event[0] for event in adapter.events] == [
        "scenario:disruption",
        "scenario:repair",
    ]


def test_unsupported_scenario_event_fails_closed() -> None:
    runner, _ = _runner(_scenario(event_type=EventType.ROAD_CLOSURE))

    with pytest.raises(ValueError, match="Unsupported scenario event type"):
        runner.run_isolated("scenario:events")


def test_scenario_event_beyond_horizon_fails_closed() -> None:
    scenario = _scenario()
    scenario.events[1] = replace(scenario.events[1], simulation_time=601.0)
    runner, _ = _runner(scenario)

    with pytest.raises(ValueError, match="outside simulation horizon"):
        runner.run_isolated("scenario:events")


def test_scenario_event_runs_are_reproducible() -> None:
    first_runner, _ = _runner(_scenario())
    second_runner, _ = _runner(_scenario())

    first = first_runner.run_isolated("scenario:events")
    second = second_runner.run_isolated("scenario:events")

    assert first.run_hash == second.run_hash
    assert first.events_processed == second.events_processed
