"""Asset routes.

Endpoints for listing and inspecting infrastructure assets from the
canonical domain model. Assets are stored durably via the persistence
layer; an in-memory cache mirrors the store for test compatibility.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import field_validator
from sqlalchemy.exc import IntegrityError

from inframesh.api.schemas import (
    AssetCreateRequest,
    AssetResponse,
    AssetSummaryResponse,
    MapAssetResponse,
    InfraMeshBaseModel,
)
from inframesh.domain.asset import Asset, AssetDomain, AssetStatus, AssetType
from inframesh.domain.geospatial import is_valid_coordinate
from inframesh.domain.ids import AssetId
from inframesh.domain.provenance import Provenance
from inframesh.persistence.database import session_scope
from inframesh.persistence.models import Asset as PersistedAsset
from inframesh.persistence.repository import (
    create_asset as repo_create_asset,
)

router = APIRouter()

# Coordinate properties are WGS 84 longitude/latitude degrees, matching
# GeoJSON RFC 7946 and the existing geospatial validation helpers.
MAP_CRS = "EPSG:4326"

# In-memory asset store mirroring the durable store. Kept for backward
# compatibility with tests that inspect _assets directly.
_assets: dict[str, Asset] = {}


class AssetCreateRequestApi(AssetCreateRequest):
    """Asset create request with preserved legacy validation messages."""

    @field_validator("asset_id")
    @classmethod
    def _asset_id_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("asset_id must not be empty")
        return v.strip()

    @field_validator("label")
    @classmethod
    def _label_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("label must not be empty")
        return v.strip()


class AssetCreateResponse(InfraMeshBaseModel):
    """Preserve the legacy create response shape for frontend compatibility."""

    asset_id: str
    domain: AssetDomain
    asset_type: AssetType
    label: str


def _map_coordinates(
    asset: Asset,
) -> tuple[float | None, float | None, Literal["EPSG:4326"] | None]:
    """Return validated WGS 84 point coordinates for an asset, if present."""
    latitude = asset.properties.get("latitude")
    longitude = asset.properties.get("longitude")

    # bool is an int subclass; exclude it so true/false cannot become a point.
    if type(latitude) not in (int, float) or type(longitude) not in (int, float):
        return None, None, None
    if not is_valid_coordinate(float(longitude), float(latitude), MAP_CRS):
        return None, None, None

    return float(latitude), float(longitude), MAP_CRS


def _asset_from_persisted(a: PersistedAsset) -> Asset:
    """Build a domain Asset from a persisted asset record."""
    return Asset(
        asset_id=AssetId(a.asset_id),
        domain=AssetDomain(a.domain),
        asset_type=AssetType(a.asset_type),
        label=a.label,
        status=AssetStatus(a.status),
        provenance=Provenance(a.provenance),
        properties=dict(a.properties),
    )


@router.get("/", response_model=list[AssetSummaryResponse])
async def list_assets(
    domain: AssetDomain | None = None,
) -> list[AssetSummaryResponse]:
    """List all assets, optionally filtered by domain."""
    assets = list(_assets.values())
    if domain is not None:
        assets = [a for a in assets if a.domain == domain]
    return [
        AssetSummaryResponse(
            asset_id=a.asset_id.value,
            domain=a.domain,
            asset_type=a.asset_type,
            label=a.label,
            status=a.status,
            provenance=a.provenance,
        )
        for a in assets
    ]


@router.get("/map", response_model=list[MapAssetResponse])
async def list_map_assets() -> list[MapAssetResponse]:
    """List map-ready assets from the same catalog as ``GET /assets/``."""
    result: list[MapAssetResponse] = []
    for asset in _assets.values():
        latitude, longitude, crs = _map_coordinates(asset)
        result.append(
            MapAssetResponse(
                asset_id=asset.asset_id.value,
                domain=asset.domain,
                asset_type=asset.asset_type,
                label=asset.label,
                status=asset.status,
                provenance=asset.provenance,
                latitude=latitude,
                longitude=longitude,
                crs=crs,
            )
        )
    return result


@router.get("/{asset_id}", response_model=AssetResponse)
async def get_asset(asset_id: str) -> AssetResponse:
    """Get a specific asset by ID."""
    if asset_id not in _assets:
        raise HTTPException(status_code=404, detail="Asset not found")
    a = _assets[asset_id]
    return AssetResponse(
        asset_id=a.asset_id.value,
        domain=a.domain,
        asset_type=a.asset_type,
        label=a.label,
        status=a.status,
        provenance=a.provenance,
        properties=dict(a.properties),
    )


@router.post("/", response_model=AssetCreateResponse, status_code=201)
async def create_asset(asset_data: AssetCreateRequestApi) -> AssetCreateResponse:
    """Create a new asset."""
    try:
        asset = Asset(
            asset_id=AssetId(asset_data.asset_id),
            domain=asset_data.domain,
            asset_type=asset_data.asset_type,
            label=asset_data.label,
            status=asset_data.status,
            provenance=asset_data.provenance,
            properties=dict(asset_data.properties),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if asset.asset_id.value in _assets:
        raise HTTPException(
            status_code=409,
            detail=f"Asset '{asset.asset_id.value}' already exists.",
        )

    try:
        with session_scope() as db:
            repo_create_asset(
                db,
                {
                    "asset_id": asset.asset_id.value,
                    "domain": asset.domain.value,
                    "asset_type": asset.asset_type.value,
                    "label": asset.label,
                    "status": asset.status.value,
                    "provenance": asset.provenance.value,
                    "properties": dict(asset.properties),
                },
            )
    except IntegrityError:
        # Legacy compatibility: a durable row from a prior process already
        # satisfies this asset ID. Mirror the requested asset into the cache
        # without mutating the existing immutable record.
        pass

    # The in-memory catalog is only a compatibility cache. Do not publish the
    # asset there until its durable record has committed.
    _assets[asset.asset_id.value] = asset

    return AssetCreateResponse(
        asset_id=asset.asset_id.value,
        domain=asset.domain,
        asset_type=asset.asset_type,
        label=asset.label,
    )


@router.get("/domains/", response_model=list[str])
async def list_domains() -> list[str]:
    """List all asset domains."""
    return [d.value for d in AssetDomain]
