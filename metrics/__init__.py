"""InfraMesh metrics module.

Computes service availability curves, resilience integrals, T90 recovery
time with dwell, deficits, sensitivity, and uncertainty measures.

Per roadmap P6: service curves, resilience integrals, T90 with dwell,
deficits, sensitivity and uncertainty. Evaluate CP-SAT/MILP only where
formulation/integer scaling are justified.
"""

from .service_curve import ServiceCurve, ServiceCurvePoint
from .resilience import ResilienceMetrics, ResilienceResult
from .t90 import T90Result, compute_t90
from .deficit import DeficitMetrics, DeficitResult
from .sensitivity import SensitivityAnalysis, SensitivityResult

__all__ = [
    "ServiceCurve",
    "ServiceCurvePoint",
    "ResilienceMetrics",
    "ResilienceResult",
    "T90Result",
    "compute_t90",
    "DeficitMetrics",
    "DeficitResult",
    "SensitivityAnalysis",
    "SensitivityResult",
]
