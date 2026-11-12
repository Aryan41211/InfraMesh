"""InfraMesh API package.

FastAPI backend providing REST endpoints for:
- Infrastructure asset inspection
- Scenario creation and configuration
- Simulation execution and status
- Results and metrics
- Dependency evaluation

Designed per architecture/system_architecture.md module map:
api/ — request/response validation and application-service delegation only.
"""

from .main import app

__all__ = ["app"]
