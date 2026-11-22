"""Deterministic event queue for the simulation coordinator.

Events are ordered by simulation time, then priority, then insertion
order. The queue is deterministic: the same sequence of event insertions
always produces the same dequeue order. Queue contents are serializable so
a restored coordinator resumes the same event stream.
"""

from __future__ import annotations

import heapq
from typing import Any, Optional

from .event import EventStatus, SimulationEvent


class EventQueue:
    """Min-heap based event queue with deterministic ordering.

    Events are compared by integer simulation microseconds, priority and a
    queue insertion counter. The counter ensures deterministic tie-breaking
    for events with identical time and priority.
    """

    def __init__(self) -> None:
        self._heap: list[tuple[int, int, int, SimulationEvent]] = []
        self._insertion_counter: int = 0

    def push(self, event: SimulationEvent) -> None:
        """Push an event onto the queue."""
        time_us, priority, _ = event.ordering_key
        entry = (time_us, priority, self._insertion_counter, event)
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

    def events_in_order(self) -> list[SimulationEvent]:
        """Return queued events in deterministic dequeue order."""
        return [event for _, _, _, event in sorted(self._heap)]

    def pending_event_ids(self) -> list[str]:
        """Return queued event IDs in deterministic dequeue order."""
        return [event.event_id for event in self.events_in_order()]

    def get(self, event_id: str) -> Optional[SimulationEvent]:
        """Return a queued event by ID, or None when it is absent."""
        return next(
            (
                event
                for _, _, _, event in self._heap
                if event.event_id == event_id
            ),
            None,
        )

    def remove(self, event_id: str) -> Optional[SimulationEvent]:
        """Remove and return a queued event by ID, or None when absent.

        The insertion counter is not rewound: removal must not change the
        relative tie-breaking order of the remaining events.
        """
        for index, (_, _, _, event) in enumerate(self._heap):
            if event.event_id == event_id:
                _, _, _, removed = self._heap.pop(index)
                heapq.heapify(self._heap)
                return removed
        return None

    def cancel(self, event_id: str) -> bool:
        """Mark a queued event cancelled.

        The event remains in the queue so cancellation is observable and
        checkpointable; the coordinator skips cancelled events when popped.
        Returns True when a scheduled event was cancelled.
        """
        event = self.get(event_id)
        if event is None or event.status is not EventStatus.SCHEDULED:
            return False
        event.status = EventStatus.CANCELLED
        return True

    def to_dict(self) -> dict[str, Any]:
        """Serialize queue contents and insertion counter."""
        return {
            "insertion_counter": self._insertion_counter,
            "events": [event.to_dict() for event in self.events_in_order()],
        }

    @classmethod
    def from_dict(cls, record: dict[str, Any]) -> EventQueue:
        """Restore a queue from a checkpoint record."""
        queue = cls()
        for event_record in record.get("events", []):
            queue.push(SimulationEvent.from_dict(event_record))
        queue._insertion_counter = int(record.get("insertion_counter", len(queue)))
        return queue
