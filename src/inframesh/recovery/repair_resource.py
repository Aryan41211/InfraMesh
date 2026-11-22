"""Repair resource model.

Represents a crew or equipment resource with a skill class, explicit
capacity, depot location and availability. The scheduler assigns repair
tasks only through :meth:`RepairResource.can_assign` and
:meth:`RepairResource.assign`, so capacity and availability are enforced at
one place.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class Skill:
    """A skill class with a name and proficiency level [0,1]."""

    name: str
    proficiency: float = 1.0

    def __post_init__(self) -> None:
        if not 0.0 <= self.proficiency <= 1.0:
            raise ValueError(
                f"proficiency must be in [0, 1], got {self.proficiency}"
            )


@dataclass(frozen=True)
class ResourceAssignment:
    """One active, capacity-consuming assignment of a repair resource."""

    task_id: str
    start_time_hours: float
    completion_time_hours: float
    units: int = 1

    def __post_init__(self) -> None:
        if self.units < 1:
            raise ValueError("assignment units must be >= 1")
        if self.completion_time_hours < self.start_time_hours:
            raise ValueError("assignment completion must not precede start")


@dataclass
class RepairResource:
    """A repair resource (crew or equipment) with explicit capacity.

    ``quantity`` is the number of interchangeable units this resource can
    run concurrently. Active assignments are recorded individually so a
    multi-unit job reserves all of its required capacity at once.
    """

    resource_id: str
    skill: Skill
    quantity: int = 1
    depot_id: Optional[str] = None
    available_from_hours: float = 0.0
    current_task_id: Optional[str] = None
    task_start_time_hours: Optional[float] = None
    assignments: list[ResourceAssignment] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.quantity < 1:
            raise ValueError("quantity must be >= 1")
        if self.available_from_hours < 0:
            raise ValueError("available_from_hours must be non-negative")
        if not isinstance(self.skill, Skill):
            self.skill = Skill(
                name=str(self.skill.name),
                proficiency=float(self.skill.proficiency),
            )

    @property
    def capacity(self) -> int:
        """Maximum number of units this resource can run concurrently."""
        return int(self.quantity)

    @property
    def capacity_used(self) -> int:
        """Units currently reserved by active assignments."""
        return sum(assignment.units for assignment in self.assignments)

    @property
    def available_capacity(self) -> int:
        """Units still available for concurrent assignment."""
        return max(0, self.capacity - self.capacity_used)

    @property
    def is_idle(self) -> bool:
        """True if the resource has no active assignments."""
        return not self.assignments

    def can_assign(
        self,
        required_skill: str,
        units: int,
        time_hours: float,
    ) -> bool:
        """Return True when this resource can take a job at ``time_hours``."""
        return (
            self.skill.name == required_skill
            and self.skill.proficiency > 0.0
            and units >= 1
            and units <= self.available_capacity
            and self.available_from_hours <= time_hours
        )

    def assign(
        self,
        task_id: str,
        start_time_hours: float,
        completion_time_hours: Optional[float] = None,
        units: int = 1,
    ) -> None:
        """Reserve capacity for a task.

        The two-argument form is retained for existing callers; the
        completion time defaults to the start time in that case.
        """
        if units < 1:
            raise ValueError("assignment units must be >= 1")
        if units > self.available_capacity:
            raise ValueError(
                f"{self.resource_id} has no capacity for {units} unit(s)"
            )
        if start_time_hours < self.available_from_hours:
            raise ValueError(
                f"{self.resource_id} is unavailable before "
                f"{self.available_from_hours}"
            )
        completion = (
            start_time_hours
            if completion_time_hours is None
            else completion_time_hours
        )
        self.assignments.append(
            ResourceAssignment(
                task_id=task_id,
                start_time_hours=start_time_hours,
                completion_time_hours=completion,
                units=units,
            )
        )
        self._sync_scalar_state()

    def release(
        self,
        task_id: Optional[str] = None,
        *,
        completion_time_hours: Optional[float] = None,
    ) -> None:
        """Release an assignment and advance availability to its end.

        Releasing a failed job uses the same mechanism; the caller decides
        the effective failure time passed in ``completion_time_hours``.
        """
        if not self.assignments:
            if task_id is not None:
                raise ValueError(
                    f"{self.resource_id} is not assigned to {task_id}"
                )
            raise ValueError(f"{self.resource_id} has no active assignment")
        if task_id is None:
            assignment = self.assignments[0]
        else:
            assignment = next(
                (
                    item
                    for item in self.assignments
                    if item.task_id == task_id
                ),
                None,
            )
            if assignment is None:
                raise ValueError(
                    f"{self.resource_id} is not assigned to {task_id}"
                )

        release_time = (
            assignment.completion_time_hours
            if completion_time_hours is None
            else completion_time_hours
        )
        self.assignments.remove(assignment)
        self.available_from_hours = max(
            self.available_from_hours, release_time
        )
        self._sync_scalar_state()

    def _sync_scalar_state(self) -> None:
        """Keep the legacy scalar fields derived from active assignments."""
        first = self.assignments[0] if self.assignments else None
        self.current_task_id = first.task_id if first else None
        self.task_start_time_hours = first.start_time_hours if first else None

    def reset_for_reschedule(self, available_from_hours: float = 0.0) -> None:
        """Clear active state so the resource can be used in a new schedule."""
        self.assignments = []
        self.available_from_hours = available_from_hours
        self._sync_scalar_state()

    def to_dict(self) -> dict[str, Any]:
        """Return a checkpointable representation of this resource."""
        return {
            "resource_id": self.resource_id,
            "skill": {
                "name": self.skill.name,
                "proficiency": self.skill.proficiency,
            },
            "quantity": self.quantity,
            "depot_id": self.depot_id,
            "available_from_hours": self.available_from_hours,
            "current_task_id": self.current_task_id,
            "task_start_time_hours": self.task_start_time_hours,
            "assignments": [
                {
                    "task_id": item.task_id,
                    "start_time_hours": item.start_time_hours,
                    "completion_time_hours": item.completion_time_hours,
                    "units": item.units,
                }
                for item in self.assignments
            ],
        }

    @classmethod
    def from_dict(cls, record: dict[str, Any]) -> RepairResource:
        """Restore a resource from a checkpoint record."""
        skill_data = record["skill"]
        skill = Skill(
            name=str(skill_data["name"]),
            proficiency=float(skill_data.get("proficiency", 1.0)),
        )
        resource = cls(
            resource_id=str(record["resource_id"]),
            skill=skill,
            quantity=int(record.get("quantity", 1)),
            depot_id=record.get("depot_id"),
            available_from_hours=float(record.get("available_from_hours", 0.0)),
        )
        for item in record.get("assignments", []):
            resource.assignments.append(
                ResourceAssignment(
                    task_id=str(item["task_id"]),
                    start_time_hours=float(item["start_time_hours"]),
                    completion_time_hours=float(item["completion_time_hours"]),
                    units=int(item.get("units", 1)),
                )
            )
        resource._sync_scalar_state()
        return resource


def travel_time_hours(
    depot_a_id: str,
    depot_b_id: str,
    travel_speed_kmh: float = 40.0,
    depot_distances_km: Optional[dict[str, dict[str, float]]] = None,
) -> float:
    """Approximate travel time between depots in hours.

    Uses a simple distance/speed model. If depot_distances_km is
    provided, looks up the distance; otherwise assumes 10 km default.
    """
    distance_km = 10.0
    if depot_distances_km:
        row = depot_distances_km.get(depot_a_id, {})
        distance_km = row.get(depot_b_id, 10.0)
    if depot_a_id == depot_b_id:
        distance_km = 0.0
    return distance_km / travel_speed_kmh
