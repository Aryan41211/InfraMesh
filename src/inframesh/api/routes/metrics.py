"""Metrics routes.

Endpoints for computing resilience, deficit, and T90 metrics from
service curves.
"""

from __future__ import annotations

from fastapi import APIRouter

from inframesh.api.schemas import (
    DeficitResponse,
    ResilienceResponse,
    ServiceCurveRequest,
    T90Response,
)
from inframesh.metrics.service_curve import ServiceCurve
from inframesh.metrics.resilience import ResilienceMetrics
from inframesh.metrics.deficit import DeficitMetrics
from inframesh.metrics.t90 import compute_t90

router = APIRouter()


def _curve_from_request(request: ServiceCurveRequest) -> ServiceCurve:
    """Build a validated service curve from a typed API request."""
    curve = ServiceCurve(
        service_id=request.service_id,
        baseline_availability=request.baseline_availability,
    )
    for point in request.points:
        curve.add_point(point.time, point.availability)
    return curve


@router.post("/resilience", response_model=ResilienceResponse)
async def compute_resilience(request: ServiceCurveRequest) -> ResilienceResponse:
    """Compute resilience metrics from a typed service-curve request."""
    curve = _curve_from_request(request)
    horizon = request.horizon_seconds if request.horizon_seconds is not None else 3600.0
    result = ResilienceMetrics().compute(curve, horizon)
    return ResilienceResponse(
        service_id=result.service_id,
        resilience_integral=result.resilience_integral,
        total_service_loss=result.total_service_loss,
        average_availability=result.average_availability,
        min_availability=result.min_availability,
        horizon_seconds=result.horizon_seconds,
        resilience_score=result.resilience_score,
    )


@router.post("/deficit", response_model=DeficitResponse)
async def compute_deficit(request: ServiceCurveRequest) -> DeficitResponse:
    """Compute deficit metrics from a typed service-curve request."""
    curve = _curve_from_request(request)
    horizon = request.horizon_seconds if request.horizon_seconds is not None else 3600.0
    result = DeficitMetrics().compute(curve, horizon)
    return DeficitResponse(
        service_id=result.service_id,
        max_deficit=result.max_deficit,
        average_deficit=result.average_deficit,
        cumulative_deficit=result.cumulative_deficit,
        horizon_seconds=result.horizon_seconds,
    )


@router.post("/t90", response_model=T90Response)
async def compute_t90_endpoint(request: ServiceCurveRequest) -> T90Response:
    """Compute T90 recovery time from a typed service-curve request."""
    curve = _curve_from_request(request)
    result = compute_t90(
        curve,
        threshold_fraction=request.threshold_fraction,
        dwell_seconds=request.dwell_seconds,
        horizon_seconds=request.horizon_seconds,
    )
    return T90Response(
        service_id=result.service_id,
        t90_seconds=result.t90_seconds,
        recovered=result.recovered,
        threshold_fraction=result.threshold_fraction,
        dwell_seconds=result.dwell_seconds,
        baseline_availability=result.baseline_availability,
    )
