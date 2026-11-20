"""Metrics routes.

Endpoints for computing resilience, deficit, and T90 metrics from
service curves.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from inframesh.metrics.service_curve import ServiceCurve
from inframesh.metrics.resilience import ResilienceMetrics
from inframesh.metrics.deficit import DeficitMetrics
from inframesh.metrics.t90 import compute_t90

router = APIRouter()


@router.post("/resilience", response_model=dict[str, Any])
async def compute_resilience(metric_data: dict[str, Any]) -> dict[str, Any]:
    """Compute resilience metrics from a service curve."""
    try:
        curve = ServiceCurve(
            service_id=metric_data.get("service_id", "unknown"),
            baseline_availability=metric_data.get(
                "baseline_availability", 1.0
            ),
        )
        for p in metric_data.get("points", []):
            curve.add_point(p["time"], p["availability"])
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    horizon = metric_data.get("horizon_seconds", 3600.0)
    result = ResilienceMetrics().compute(curve, horizon)

    return {
        "service_id": result.service_id,
        "resilience_integral": result.resilience_integral,
        "total_service_loss": result.total_service_loss,
        "average_availability": result.average_availability,
        "min_availability": result.min_availability,
        "horizon_seconds": result.horizon_seconds,
        "resilience_score": result.resilience_score,
    }


@router.post("/deficit", response_model=dict[str, Any])
async def compute_deficit(metric_data: dict[str, Any]) -> dict[str, Any]:
    """Compute deficit metrics from a service curve."""
    try:
        curve = ServiceCurve(
            service_id=metric_data.get("service_id", "unknown"),
            baseline_availability=metric_data.get(
                "baseline_availability", 1.0
            ),
        )
        for p in metric_data.get("points", []):
            curve.add_point(p["time"], p["availability"])
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    horizon = metric_data.get("horizon_seconds", 3600.0)
    result = DeficitMetrics().compute(curve, horizon)

    return {
        "service_id": result.service_id,
        "max_deficit": result.max_deficit,
        "average_deficit": result.average_deficit,
        "cumulative_deficit": result.cumulative_deficit,
        "horizon_seconds": result.horizon_seconds,
    }


@router.post("/t90", response_model=dict[str, Any])
async def compute_t90_endpoint(metric_data: dict[str, Any]) -> dict[str, Any]:
    """Compute T90 recovery time from a service curve."""
    try:
        curve = ServiceCurve(
            service_id=metric_data.get("service_id", "unknown"),
            baseline_availability=metric_data.get(
                "baseline_availability", 1.0
            ),
        )
        for p in metric_data.get("points", []):
            curve.add_point(p["time"], p["availability"])
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    threshold = metric_data.get("threshold_fraction", 0.9)
    dwell = metric_data.get("dwell_seconds", 0.0)
    horizon = metric_data.get("horizon_seconds", None)

    result = compute_t90(curve, threshold_fraction=threshold, dwell_seconds=dwell, horizon_seconds=horizon)

    return {
        "service_id": result.service_id,
        "t90_seconds": result.t90_seconds,
        "recovered": result.recovered,
        "threshold_fraction": result.threshold_fraction,
        "dwell_seconds": result.dwell_seconds,
        "baseline_availability": result.baseline_availability,
    }
