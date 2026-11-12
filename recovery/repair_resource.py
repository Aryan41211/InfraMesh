"""Repair resource model.

Represents a crew or equipment resource with a skill class, quantity,
depot location, and availability. Resources are assigned to repair tasks
by the scheduler according to the selected policy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Skill:
    """A skill class with a name and proficiency level [0,1]."""

    name: str
    proficiency: float = 1.0

    def __post_init__(self) -> None:
        if not 0.0 <= self.proficiency <= 1.0:
            raise ValueError(
                f"proficiency must be in [0, 1], got {self.proficiency}"
            )


@dataclass
class RepairResource:
    """A repair resource (crew or equipment).

    Attributes:
        resource_id: stable resource identifier.
        skill: skill class this resource can perform.
        quantity: number of crew members or units available.
        depot_id: depot location identifier.
        available_from_hours: simulation time when resource becomes available.
        current_task_id: task currently assigned (None if idle).
        task_start_time_hours: when current task started (None if idle).
    """

    resource_id: str
    skill: Skill
    quantity: int = 1
    depot_id: Optional[str] = None
    available_from_hours: float = 0.0
    current_task_id: Optional[str] = None
    task_start_time_hours: Optional[float] = None

    def __post_init__(self) -> None:
        if self.quantity < 1:
            raise ValueError("quantity must be >= 1")

    @property
    def is_idle(self) -> bool:
        """True if the resource is not assigned to a task."""
        return self.current_task_id is None

    def assign(self, task_id: str, start_time_hours: float) -> None:
        """Assign this resource to a task."""
        self.current_task_id = task_id
        self.task_start_time_hours = start_time_hours

    def release(self) -> None:
        """Release the resource from its current task."""
        self.current_task_id = None
        self.task_start_time_hours = None
        self.available_from_hours = self.task_start_time_hours or 0.0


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
