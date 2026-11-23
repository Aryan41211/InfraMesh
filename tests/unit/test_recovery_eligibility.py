"""Tests for dependency-aware service restoration eligibility."""

from __future__ import annotations

import pytest

from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.provenance import Provenance
from inframesh.domain.units import MEGAWATT
from inframesh.recovery.eligibility import (
    ServiceRestorationStatus,
    apply_service_restoration,
    evaluate_service_restoration,
)
from inframesh.recovery.policy import FIFOPolicy
from inframesh.recovery.repair_resource import RepairResource, Skill
from inframesh.recovery.repair_task import RepairStatus, RepairTask
from inframesh.recovery.scheduler import Scheduler


def _dependency(
    dependency_id: str,
    supplier: str,
    consumer: str,
    *,
    delay_seconds: float = 0.0,
) -> Dependency:
    return Dependency(
        dependency_id=DependencyId(dependency_id),
        supplier_asset_id=AssetId(supplier),
        consumer_asset_id=AssetId(consumer),
        supplier_port_id=PortId(f"port:{supplier}"),
        consumer_port_id=PortId(f"port:{consumer}"),
        service_type="power",
        unit=MEGAWATT,
        response_function=DependencyResponse.PROPORTIONAL,
        delay_seconds=delay_seconds,
        provenance=Provenance.ASSUMED,
    )


def _completed_task(task_id: str, asset_id: str) -> RepairTask:
    task = RepairTask(
        task_id=task_id,
        asset_id=AssetId(asset_id),
        required_skill="electrical",
        duration_hours=1.0,
        failure_time_hours=0.0,
    )
    task.mark_scheduled(1.0, 2.0)
    task.mark_started(1.0)
    task.mark_completed(2.0)
    return task


def test_service_is_restored_when_dependency_target_is_full() -> None:
    task = _completed_task("task:pump", "asset:pump")
    dependency = _dependency("dep:line-pump", "asset:line", "asset:pump")

    check = evaluate_service_restoration(
        task,
        dependencies=[dependency],
        port_availability={
            PortId("port:asset:line"): 1.0,
            PortId("port:asset:pump"): 0.0,
        },
        service_port_id=PortId("port:asset:pump"),
    )

    assert check.status is ServiceRestorationStatus.RESTORED
    assert check.unresolved_dependencies == ()
    assert check.cycle_detected is False


def test_service_stays_blocked_when_supplier_is_unavailable() -> None:
    task = _completed_task("task:pump", "asset:pump")
    dependency = _dependency("dep:line-pump", "asset:line", "asset:pump")

    check = evaluate_service_restoration(
        task,
        dependencies=[dependency],
        port_availability={
            PortId("port:asset:line"): 0.0,
            PortId("port:asset:pump"): 0.0,
        },
        service_port_id=PortId("port:asset:pump"),
    )

    assert check.status is ServiceRestorationStatus.BLOCKED_BY_DEPENDENCY
    assert check.unresolved_dependencies == ("dep:line-pump",)


def test_propagation_delay_prevents_immediate_restoration() -> None:
    task = _completed_task("task:pump", "asset:pump")
    dependency = _dependency(
        "dep:line-pump",
        "asset:line",
        "asset:pump",
        delay_seconds=300.0,
    )
    availability = {
        PortId("port:asset:line"): 1.0,
        PortId("port:asset:pump"): 0.0,
    }

    before = evaluate_service_restoration(
        task,
        dependencies=[dependency],
        port_availability=availability,
        service_port_id=PortId("port:asset:pump"),
        simulation_time_seconds=0.0,
    )
    after = evaluate_service_restoration(
        task,
        dependencies=[dependency],
        # The caller applies the pending Prompt 4B change at its effective
        # time before verifying restoration again.
        port_availability={
            PortId("port:asset:line"): 1.0,
            PortId("port:asset:pump"): 1.0,
        },
        service_port_id=PortId("port:asset:pump"),
        simulation_time_seconds=300.0,
    )

    assert before.status is ServiceRestorationStatus.BLOCKED_BY_DEPENDENCY
    assert before.effective_time_seconds == pytest.approx(300.0)
    assert after.status is ServiceRestorationStatus.RESTORED


def test_cycle_is_reported_without_iteration() -> None:
    task = _completed_task("task:pump", "asset:pump")
    dependencies = [
        _dependency("dep:a-b", "asset:a", "asset:b"),
        _dependency("dep:b-a", "asset:b", "asset:a"),
    ]

    check = evaluate_service_restoration(
        task,
        dependencies=dependencies,
        port_availability={
            PortId("port:asset:a"): 1.0,
            PortId("port:asset:b"): 1.0,
            PortId("port:asset:pump"): 1.0,
        },
        service_port_id=PortId("port:asset:pump"),
    )

    assert check.status is ServiceRestorationStatus.BLOCKED_BY_DEPENDENCY
    assert check.cycle_detected is True
    assert check.unresolved_dependencies == ("dep:a-b", "dep:b-a")


def test_missing_service_port_is_a_coupling_blocker() -> None:
    task = _completed_task("task:pump", "asset:pump")

    check = evaluate_service_restoration(
        task,
        dependencies=[],
        port_availability={},
        service_port_id=PortId("port:asset:pump"),
    )

    assert check.status is ServiceRestorationStatus.BLOCKED_BY_COUPLING
    assert check.unresolved_dependencies == ("missing-port:port:asset:pump",)


def test_non_completed_task_cannot_be_service_verified() -> None:
    task = RepairTask(
        task_id="task:pump",
        asset_id=AssetId("asset:pump"),
        required_skill="electrical",
        duration_hours=1.0,
    )

    with pytest.raises(ValueError, match="completed"):
        evaluate_service_restoration(
            task,
            dependencies=[],
            port_availability={PortId("port:asset:pump"): 1.0},
            service_port_id=PortId("port:asset:pump"),
        )


def test_apply_service_restoration_records_unresolved_dependencies() -> None:
    task = _completed_task("task:pump", "asset:pump")
    dependency = _dependency("dep:line-pump", "asset:line", "asset:pump")
    check = evaluate_service_restoration(
        task,
        dependencies=[dependency],
        port_availability={
            PortId("port:asset:line"): 0.0,
            PortId("port:asset:pump"): 0.0,
        },
        service_port_id=PortId("port:asset:pump"),
    )

    apply_service_restoration(task, check)

    assert task.status is RepairStatus.COMPLETED
    assert task.service_status is ServiceRestorationStatus.BLOCKED_BY_DEPENDENCY
    assert task.unresolved_dependencies == ["dep:line-pump"]


def test_scheduler_uses_restoration_checker_after_physical_completion() -> None:
    dependency = _dependency("dep:line-pump", "asset:line", "asset:pump")
    task = RepairTask(
        task_id="task:pump",
        asset_id=AssetId("asset:pump"),
        required_skill="electrical",
        duration_hours=1.0,
        failure_time_hours=0.0,
    )
    scheduler = Scheduler(
        policy=FIFOPolicy(),
        resources=[RepairResource("crew:1", Skill("electrical"))],
        restoration_checker=lambda completed, at_hours: evaluate_service_restoration(
            completed,
            dependencies=[dependency],
            port_availability={
                PortId("port:asset:line"): 1.0,
                PortId("port:asset:pump"): 0.0,
            },
            service_port_id=PortId("port:asset:pump"),
            simulation_time_seconds=at_hours * 3600.0,
        ),
    )
    scheduler.add_task(task)

    result = scheduler.schedule()

    assert result.all_tasks_completed is True
    assert task.status is RepairStatus.COMPLETED
    assert task.service_status is ServiceRestorationStatus.RESTORED
