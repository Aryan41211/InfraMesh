"""Base adapter contract for all InfraMesh domain adapters.

Every domain adapter (power, water, transport) implements this interface.
The adapter translates a solver-native network into the canonical
``domain`` model (Asset, ServicePort, Dependency) and validates itself
before any coupling to the simulation coordinator (P3).

Design rules:
* Adapters expose stable canonical contracts, not solver-native objects.
* Adapter validation runs before coupling (P2 gate).
* Solver dependencies are optional imports; an adapter must report
  clearly when its solver is not installed.
* All adapter inputs/outputs are hash-addressed for reproducibility.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from domain.asset import Asset, AssetDomain, AssetType
from domain.dependency import Dependency
from domain.ids import AssetId, DependencyId, PortId
from domain.port import PortDirection, ServicePort
from domain.provenance import Provenance
from domain.serialization import model_hash
from domain.topology import EdgeDirection, Topology, TopologyDomain, TopologyEdge, TopologyNode, TopologyNodeType
from domain.units import Quantity, Unit


class AdapterStatus(str, Enum):
    """Adapter lifecycle status."""

    NOT_READY = "not_ready"
    READY = "ready"
    VALIDATED = "validated"
    FAILED = "failed"


@dataclass
class AdapterResult:
    """Result of an adapter build/validate operation."""

    status: AdapterStatus
    assets: list[Asset] = field(default_factory=list)
    ports: list[ServicePort] = field(default_factory=list)
    dependencies: list[Dependency] = field(default_factory=list)
    topology: Optional[Topology] = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    config_hash: Optional[str] = None
    solver_version: Optional[str] = None
    solver_name: Optional[str] = None


class AdapterValidationError(Exception):
    """Raised when an adapter fails its own validation before coupling."""

    pass


class BaseAdapter:
    """Abstract base class for InfraMesh domain adapters.

    Subclasses must implement:
    * ``solver_name`` - human-readable solver name
    * ``build()`` - translate solver-native input to canonical model
    * ``validate()`` - run adapter self-validation (P2 gate)
    """

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        self.config = config or {}
        self.status = AdapterStatus.NOT_READY
        self._last_result: Optional[AdapterResult] = None

    @property
    def solver_name(self) -> str:
        """Human-readable solver name (e.g. "pandapower", "WNTR", "NetworkX")."""
        raise NotImplementedError

    @property
    def domain(self) -> AssetDomain:
        """Infrastructure domain this adapter serves."""
        raise NotImplementedError

    def build(self, solver_input: Any = None) -> AdapterResult:
        """Translate solver-native input into the canonical model.

        Args:
            solver_input: solver-native network object or path.

        Returns:
            AdapterResult with canonical assets, ports, dependencies,
            topology and validation status.
        """
        result = self._build_impl(solver_input)
        self.status = result.status
        self._last_result = result
        return result

    def _build_impl(self, solver_input: Any) -> AdapterResult:
        """Subclass implementation of build()."""
        raise NotImplementedError

    def validate(self) -> bool:
        """Run adapter self-validation before coupling (P2 gate).

        Returns True if the adapter passes self-validation.
        Raises AdapterValidationError if validation fails.
        """
        raise NotImplementedError

    def config_hash(self) -> Optional[str]:
        """Return the hash of the adapter configuration, or None."""
        if not self.config:
            return None
        return model_hash(self.config)

    def is_ready(self) -> bool:
        """True if the adapter has been built and validated."""
        return self.status in (AdapterStatus.READY, AdapterStatus.VALIDATED)

    def last_result(self) -> Optional[AdapterResult]:
        """Return the last build/validate result."""
        return self._last_result
