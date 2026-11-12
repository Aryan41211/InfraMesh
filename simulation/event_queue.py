"""Deterministic event queue for the simulation coordinator.

Events are ordered by simulation time, then priority, then insertion
order. The queue is deterministic: the same sequence of event insertions
always produces the same dequeue order.
"""

from __future__ import annotations

import heapq
from typing import Any

from .event import SimulationEvent


class EventQueue:
    """Min-heap based event queue with deterministic ordering.

    Events are compared by (simulation_time, priority, inserted_at).
    The inserted_at counter ensures deterministic tie-breaking for
    events with identical time and priority.
    """

    def __init__(self) -> None:
        self._heap: list[tuple[float, int, int, SimulationEvent]] = []
        self._insertion_counter: int = 0

    def push(self, event: SimulationEvent) -> None:
        """Push an event onto the queue."""
        entry = (
            event.simulation_time,
            event.priority,
            self._insertion_counter,
            event,
        )
        heapq.heappush(self._heap, entry)
        self._insertion_counter += 1

    def pop(self) -> SimulationEvent:
        """Pop the next event in deterministic order.

        Raises IndexError if the queue is empty.
        """
        _, _, _, event = heapq.heappop(self._heap)
        return event

    def peek(self) -> Optional[SimulationEvent]:
        """Return the next event without removing it.

        Returns None if the queue is empty.
        """
        if not self._heap:
            return None
        return self._heap[0][3]

    def __len__(self) -> int:
        return len(self._heap)

    def is_empty(self) -> bool:
        return len(self._heap) == 0

    def clear(self) -> None:
        """Remove all events from the queue."""
        self._heap.clear()
        self._insertion_counter = 0


from typing import Optional  # noqa: E402
