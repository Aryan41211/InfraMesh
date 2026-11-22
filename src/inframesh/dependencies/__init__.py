"""InfraMesh dependency evaluation module.

Evaluates cross-sector service dependencies in DAG order. Given a set
of service ports with current availability fractions and a set of
dependency edges, computes the resulting availability at consumer ports
using declared response functions, thresholds, delays, and backup
endurance.

All relationships carry explicit provenance; unsupported relationships
are labelled ASSUMED.
"""

from .evaluator import (
    CascadeExplanation,
    DependencyChange,
    DependencyEvaluationPass,
    DependencyEvaluator,
    EvaluationResult,
    compute_dependency_target,
    evaluate_dependency_graph,
)
from .response import ResponseFunction, ResponseType

__all__ = [
    "DependencyEvaluator",
    "EvaluationResult",
    "CascadeExplanation",
    "DependencyChange",
    "DependencyEvaluationPass",
    "compute_dependency_target",
    "evaluate_dependency_graph",
    "ResponseFunction",
    "ResponseType",
]
