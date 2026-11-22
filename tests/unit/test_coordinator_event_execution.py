"""Tests for deterministic coordinator event execution and observability."""

from __future__ import annotations

from typing import Any, Optional

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus, BaseAdapter
from inframesh.domain.asset import AssetDomain
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    CoordinatorStatus,
    SimulationCoordinator,
)
from inframesh.simulation.event import EventStatus, EventType


class RecordingAdapter(BaseAdapter):
    """Tiny adapter that records the order of event and step calls."""

    def __init__(self, name: str = "power") -> None:
        super().__init__()
        self.name = name
        self.sequence: list[str] = []
        self.fail_event_ids: set[str] = set()
        self.supports_stepping = True
        self.status = AdapterStatus.VALIDATED
        self._last_result = AdapterResult(status=AdapterStatus.VALIDATED)

    @property
    def solver_name(self) -> str:
        return "recording-solver"

    @property
    def domain(self) -> AssetDomain:
        return AssetDomain.POWER

    def _build_impl(self, solver_input: Any = None) -> AdapterResult:
        return AdapterResult(status=AdapterStatus.VALIDATED)

    def step(
        self,
        simulation_time: float,
        timestep: int,
        conditions: Optional[dict[Any, Any]] = None,
    ) -> AdapterResult:
        self.sequence.append(f"step:{simulation_time:g}")
        return self._last_result

    def handle_event(self, event: Any) -> None:
        if event.event_id in self.fail_event_ids:
            self.sequence.append(f"event-failed:{event.simulation_time:g}")
            raise ValueError("target unavailable")
        self.sequence.append(f"event:{event.simulation_time:g}")

    def last_result(self) -> AdapterResult:
        return self._last_result


def _coordinator() -> tuple[SimulationCoordinator, RecordingAdapter]:
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300, seed=7)
    )
    adapter = RecordingAdapter()
    coordinator.register_adapter("power", adapter)
    return coordinator, adapter


def _record(coordinator: SimulationCoordinator, event_id: str) -> dict[str, Any]:
    return next(
        record
        for record in coordinator.event_records
        if record["event_id"] == event_id
    )


def test_exogenous_event_executes_before_macro_boundary_solve() -> None:
    coordinator, adapter = _coordinator()
    event_id = coordinator.schedule_event(
        simulation_time=300.0,
        event_type=EventType.POWER_DISRUPTION,
        priority=-20,
        target_adapter="power",
        target_asset="asset:line-1",
        parameters={"element_type": "line", "element_key": "0"},
    )

    manifest = coordinator.run()

    assert manifest.status == "completed"
    assert adapter.sequence == ["step:0", "event:300", "step:300"]
    record = _record(coordinator, event_id)
    assert record["status"] == EventStatus.APPLIED.value
    assert record["scheduled_time"] == 300.0
    assert record["executed_time"] == 300.0
    assert record["step_index"] == 1
    assert record["result"]["handled_by"] == ["power"]


def test_failed_event_is_observable_and_independent_events_continue() -> None:
    coordinator, adapter = _coordinator()
    failed_id = coordinator.schedule_event(
        simulation_time=150.0,
        event_type=EventType.POWER_DISRUPTION,
        priority=-20,
        target_adapter="power",
        target_asset="asset:broken",
        parameters={"element_type": "line", "element_key": "1"},
    )
    applied_id = coordinator.schedule_event(
        simulation_time=300.0,
        event_type=EventType.REPAIR_COMPLETE,
        priority=-10,
        target_adapter="power",
        target_asset="asset:other",
        parameters={"element_type": "line", "element_key": "2"},
    )
    adapter.fail_event_ids.add(failed_id)

    manifest = coordinator.run()

    assert manifest.status == "completed"
    failed = _record(coordinator, failed_id)
    applied = _record(coordinator, applied_id)
    assert failed["status"] == EventStatus.FAILED.value
    assert failed["failure"]["error_class"] == "RuntimeError"
    assert "target unavailable" in failed["failure"]["message"]
    assert applied["status"] == EventStatus.APPLIED.value
    assert adapter.sequence.count("event:300") == 1


def test_duplicate_and_out_of_range_events_are_rejected() -> None:
    coordinator, _ = _coordinator()
    coordinator.schedule_event(
        simulation_time=150.0,
        event_type=EventType.WATER_DISRUPTION,
        event_id="scenario:event:1",
    )

    with pytest.raises(ValueError, match="already scheduled"):
        coordinator.schedule_event(
            simulation_time=150.0,
            event_type=EventType.WATER_DISRUPTION,
            event_id="scenario:event:1",
        )
    with pytest.raises(ValueError, match="non-negative"):
        coordinator.schedule_event(
            simulation_time=-1.0,
            event_type=EventType.WATER_DISRUPTION,
        )
    with pytest.raises(ValueError, match="outside simulation horizon"):
        coordinator.schedule_event(
            simulation_time=600.001,
            event_type=EventType.WATER_DISRUPTION,
        )


def test_cancelled_event_is_recorded_but_not_dispatched() -> None:
    coordinator, adapter = _coordinator()
    event_id = coordinator.schedule_event(
        simulation_time=150.0,
        event_type=EventType.REPAIR_COMPLETE,
        target_adapter="power",
        parameters={"element_type": "line", "element_key": "0"},
    )
    assert coordinator.cancel_event(event_id) is True

    coordinator.run()

    assert _record(coordinator, event_id)["status"] == EventStatus.CANCELLED.value
    assert not any(item.startswith("event:") for item in adapter.sequence)


def test_repeated_run_does_not_accumulate_internal_events() -> None:
    coordinator, adapter = _coordinator()

    first = coordinator.run()
    first_internal = [
        record["event_id"]
        for record in coordinator.event_records
        if record["event_id"].startswith("internal:")
    ]
    second = coordinator.run()
    second_internal = [
        record["event_id"]
        for record in coordinator.event_records
        if record["event_id"].startswith("internal:")
    ]

    assert first_internal == second_internal
    assert coordinator.events_processed == 4
    assert adapter.sequence.count("step:0") == 2
    assert first.manifest_hash() == second.manifest_hash()
    assert coordinator.status is CoordinatorStatus.COMPLETED
