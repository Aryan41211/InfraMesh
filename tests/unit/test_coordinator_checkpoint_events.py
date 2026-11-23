"""Tests for checkpointing deterministic coordinator event state."""

from __future__ import annotations

import json
from typing import Any, Optional

from inframesh.adapters.base import AdapterResult, AdapterStatus, BaseAdapter
from inframesh.domain.asset import AssetDomain
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    SimulationCoordinator,
)
from inframesh.simulation.event import EventType
from inframesh.simulation.event_queue import EventQueue


class CheckpointAdapter(BaseAdapter):
    """Adapter with restorable state for coordinator checkpoint tests."""

    def __init__(self) -> None:
        super().__init__()
        self.status = AdapterStatus.VALIDATED
        self.supports_stepping = True
        self._last_result = AdapterResult(status=AdapterStatus.VALIDATED)
        self.sequence: list[str] = []

    @property
    def solver_name(self) -> str:
        return "checkpoint-solver"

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
        self.sequence.append(f"event:{event.simulation_time:g}")

    def checkpoint(self) -> dict[str, Any]:
        return {"sequence": list(self.sequence)}

    def restore_from_checkpoint(self, state: dict[str, Any]) -> None:
        self.sequence = list(state.get("sequence", []))

    def last_result(self) -> AdapterResult:
        return self._last_result


class CapturingQueue(EventQueue):
    """Capture a checkpoint immediately before a chosen event is popped."""

    def __init__(self, coordinator: SimulationCoordinator, at_time: float) -> None:
        super().__init__()
        self.coordinator = coordinator
        self.at_time = at_time
        self.checkpoint: dict[str, Any] | None = None

    def pop(self) -> Any:
        peeked = self.peek()
        if (
            self.checkpoint is None
            and peeked is not None
            and peeked.simulation_time == self.at_time
            and peeked.event_type.value == "macro_boundary"
        ):
            self.checkpoint = self.coordinator.checkpoint()
        return super().pop()


def _config() -> CoordinatorConfig:
    return CoordinatorConfig(
        horizon_seconds=600,
        macro_step_seconds=300,
        seed=11,
    )


def _build() -> tuple[SimulationCoordinator, CheckpointAdapter, CapturingQueue]:
    coordinator = SimulationCoordinator(_config())
    adapter = CheckpointAdapter()
    coordinator.register_adapter("power", adapter)
    queue = CapturingQueue(coordinator, at_time=300.0)
    coordinator.event_queue = queue
    coordinator.schedule_event(
        simulation_time=150.0,
        event_type=EventType.POWER_DISRUPTION,
        target_adapter="power",
        target_asset="asset:line-1",
        parameters={"element_type": "line", "element_key": "0"},
        event_id="scenario:past",
        scenario_id="scenario:checkpoint",
    )
    coordinator.schedule_event(
        simulation_time=450.0,
        event_type=EventType.REPAIR_COMPLETE,
        target_adapter="power",
        target_asset="asset:line-1",
        parameters={"element_type": "line", "element_key": "0"},
        event_id="scenario:pending",
        scenario_id="scenario:checkpoint",
    )
    return coordinator, adapter, queue


def test_checkpoint_contains_deterministic_event_state() -> None:
    coordinator, _, queue = _build()
    coordinator.run()
    assert queue.checkpoint is not None

    checkpoint = queue.checkpoint
    assert checkpoint["clock"]["current_time_us"] == 150_000_000
    assert checkpoint["event_counter"] >= 2
    assert checkpoint["executed_event_ids"] == sorted(
        checkpoint["executed_event_ids"]
    )
    assert checkpoint["internal_event_ids"] == sorted(
        checkpoint["internal_event_ids"]
    )
    assert checkpoint["event_queue"]["insertion_counter"] >= 2
    assert json.dumps(checkpoint, sort_keys=True)


def test_legacy_checkpoint_without_event_fields_still_restores() -> None:
    coordinator = SimulationCoordinator(_config())
    legacy = {
        "simulation_time": 300.0,
        "port_availability": {},
        "adapters_called": {},
        "events_processed": 1,
        "dependency_evaluations": [],
        "pending_changes": [],
        "coupling_evaluations": [],
        "service_history": [],
        "last_error": None,
        "status": "running",
        "condition_application_results": [],
        "coupling_status_records": [],
        "adapter_checkpoints": {},
    }

    coordinator.restore_from_checkpoint(legacy)

    assert coordinator.simulation_time == 300.0
    assert coordinator.clock.current_time_seconds == 300.0
    assert coordinator.event_queue.is_empty()
    assert coordinator.event_records == []


def test_checkpoint_schema_version_rejects_unsupported() -> None:
    coordinator = SimulationCoordinator(_config())
    bad = {
        "checkpoint_schema_version": 999,
        "simulation_time": 0.0,
        "port_availability": {},
        "status": "running",
    }
    import pytest

    with pytest.raises(ValueError, match="Unsupported checkpoint schema version"):
        coordinator.restore_from_checkpoint(bad)


def test_checkpoint_rejects_invalid_port_availability() -> None:
    coordinator = SimulationCoordinator(_config())
    bad = {
        "simulation_time": 0.0,
        "port_availability": {"port:bad": 2.0},
        "status": "running",
    }
    import pytest

    with pytest.raises(ValueError, match="Invalid port_availability"):
        coordinator.restore_from_checkpoint(bad)


def test_checkpoint_resume_matches_uninterrupted_run() -> None:
    original, original_adapter, queue = _build()
    original_manifest = original.run()
    assert queue.checkpoint is not None

    restored = SimulationCoordinator(_config())
    restored_adapter = CheckpointAdapter()
    restored.register_adapter("power", restored_adapter)
    restored.restore_from_checkpoint(queue.checkpoint)
    resumed_manifest = restored.run(resume_from_checkpoint=True)

    assert resumed_manifest.manifest_hash() == original_manifest.manifest_hash()
    assert restored_adapter.sequence == original_adapter.sequence
    assert restored.simulation_time == 600.0
    assert restored.clock.current_step_index == 2
    past_ids = [
        record["event_id"]
        for record in restored.event_records
        if record["event_id"] == "scenario:past"
    ]
    pending_ids = [
        record["event_id"]
        for record in restored.event_records
        if record["event_id"] == "scenario:pending"
    ]
    assert len(past_ids) == 1
    assert len(pending_ids) == 1
