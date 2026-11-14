"""Dependency graph with DAG validation and cycle rejection.

Design rules (ADR-006; cosimulation_design.md §6):

* Dependency graph must be a DAG.
* Validate with topological sort; reject cycles and report a cycle path.
* Do not try unbounded iterative propagation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


class CycleError(Exception):
    """Raised when the dependency graph contains a cycle.

    The message includes the detected cycle path so the caller can
    break it intentionally.
    """


@dataclass
class DependencyGraph:
    """Directed dependency edges: supplier asset -> consumer asset."""

    _adj: dict[str, list[str]] = field(default_factory=dict)
    _nodes: set[str] = field(default_factory=set)

    def add_edge(self, supplier: str, consumer: str, dependency_id: str) -> None:
        self._nodes.add(supplier)
        self._nodes.add(consumer)
        self._adj.setdefault(supplier, []).append((consumer, dependency_id))
        # Ensure consumer appears in adjacency even with no outgoing edges.
        self._adj.setdefault(consumer, [])

    def nodes(self) -> list[str]:
        return sorted(self._nodes)

    def edges(self) -> list[tuple[str, str, str]]:
        out: list[tuple[str, str, str]] = []
        for supplier, consumers in self._adj.items():
            for consumer, dep_id in consumers:
                out.append((supplier, consumer, dep_id))
        return out

    def topological_order(self) -> list[str]:
        """Return a topological ordering of assets.

        Raises CycleError with the cycle path if a cycle exists.
        Uses Kahn's algorithm with deterministic tie-breaking.
        """
        in_degree: dict[str, int] = {n: 0 for n in self._nodes}
        for supplier in self._adj:
            for consumer, _ in self._adj[supplier]:
                in_degree[consumer] = in_degree.get(consumer, 0) + 1

        queue = sorted(n for n in self._nodes if in_degree[n] == 0)
        order: list[str] = []
        while queue:
            node = queue.pop(0)
            order.append(node)
            for consumer, _ in sorted(self._adj.get(node, []), key=lambda x: x[0]):
                in_degree[consumer] -= 1
                if in_degree[consumer] == 0:
                    queue.append(consumer)
                    queue.sort()

        if len(order) != len(self._nodes):
            cycle = self._find_cycle()
            raise CycleError(
                "Dependency graph contains a cycle (MVP graph must be a DAG, ADR-006). "
                f"Cycle path: {' -> '.join(cycle)}"
            )
        return order

    def has_cycle(self) -> bool:
        try:
            self.topological_order()
            return False
        except CycleError:
            return True

    def _find_cycle(self) -> list[str]:
        """Return one cycle path using DFS (best-effort, for diagnostics)."""
        WHITE, GRAY, BLACK = 0, 1, 2
        color = {n: WHITE for n in self._nodes}
        parent: dict[str, Optional[str]] = {n: None for n in self._nodes}
        cycle_start: Optional[str] = None
        cycle_end: Optional[str] = None

        def dfs(u: str) -> bool:
            nonlocal cycle_start, cycle_end
            color[u] = GRAY
            for v, _ in sorted(self._adj.get(u, []), key=lambda x: x[0]):
                if color[v] == GRAY:
                    cycle_start = v
                    cycle_end = u
                    return True
                if color[v] == WHITE:
                    parent[v] = u
                    if dfs(v):
                        return True
            color[u] = BLACK
            return False

        for start in sorted(self._nodes):
            if color[start] == WHITE:
                if dfs(start):
                    break

        path: list[str] = []
        if cycle_end is not None:
            node = cycle_end
            while node is not None:
                path.append(node)
                if node == cycle_start:
                    break
                node = parent[node]
            path.reverse()
            if path and path[0] == cycle_start:
                path.append(cycle_start)
        return path

    def validate(self) -> list[str]:
        """Validate the graph is a DAG and return the topological order."""
        return self.topological_order()
