"""InfraMesh dependency evaluation module.

Evaluates cross-sector service dependencies in DAG order. Given a set
of service ports with current availability fractions and a set of
dependency edges, computes the resulting availability at consumer ports
using declared response functions, thresholds, delays, and backup
endurance.

All relationships carry explicit provenance; unsupported relationships
are labelled ASSUMED.
"""

from .evaluator import DependencyEvaluator, EvaluationResult, CascadeExplanation
from .response import ResponseFunction, ResponseType

__all__ = [
    "DependencyEvaluator",
    "EvaluationResult",
    "CascadeExplanation",
    "ResponseFunction",
    "ResponseType",
]
