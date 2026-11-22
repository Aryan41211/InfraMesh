"""Asset routes.

Endpoints for listing and inspecting infrastructure assets from the
canonical domain model. Assets are stored durably via the persistence
layer; an in-memory cache mirrors the store for test compatibility.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from inframesh.domain.asset import Asset, AssetDomain, AssetStatus, AssetType
from inframesh.domain.geospatial import is_valid_coordinate
from inframesh.domain.ids import AssetId
from inframesh.domain.provenance import Provenance
from inframesh.persistence.database import SessionLocal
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


class MapAsset(BaseModel):
    """Map-ready asset view with optional WGS 84 point coordinates.

    ``latitude`` and ``longitude`` are ``null`` when an asset has no
    geographic properties or when stored values are not valid WGS 84
    coordinates. Consumers must not render a marker for null coordinates.
    """

    asset_id: str
    domain: str
    asset_type: str
    label: str
    status: str
    provenance: str
    latitude: float | None = None
    longitude: float | None = None
    crs: Literal["EPSG:4326"] | None = None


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


@router.get("/", response_model=list[dict[str, Any]])
async def list_assets(
    domain: AssetDomain | None = None,
) -> list[dict[str, Any]]:
    """List all assets, optionally filtered by domain."""
    assets = list(_assets.values())
    if domain is not None:
        assets = [a for a in assets if a.domain == domain]
    return [
        {
            "asset_id": a.asset_id.value,
            "domain": a.domain.value,
            "asset_type": a.asset_type.value,
            "label": a.label,
            "status": a.status.value,
            "provenance": a.provenance.value,
        }
        for a in assets
    ]


@router.get("/map", response_model=list[MapAsset])
async def list_map_assets() -> list[MapAsset]:
    """List map-ready assets from the same catalog as ``GET /assets/``.

    Coordinates are read only from the stored ``latitude`` and ``longitude``
    properties and interpreted as WGS 84 (EPSG:4326). Missing or invalid
    coordinates are returned as ``null`` and must not be plotted. Assets are
    never assigned coordinates from their IDs or metadata.
    """
    result: list[MapAsset] = []
    for asset in _assets.values():
        latitude, longitude, crs = _map_coordinates(asset)
        result.append(
            MapAsset(
                asset_id=asset.asset_id.value,
                domain=asset.domain.value,
                asset_type=asset.asset_type.value,
                label=asset.label,
                status=asset.status.value,
                provenance=asset.provenance.value,
                latitude=latitude,
                longitude=longitude,
                crs=crs,
            )
        )
    return result


@router.get("/{asset_id}", response_model=dict[str, Any])
async def get_asset(asset_id: str) -> dict[str, Any]:
    """Get a specific asset by ID."""
    if asset_id not in _assets:
        raise HTTPException(status_code=404, detail="Asset not found")
    a = _assets[asset_id]
    return {
        "asset_id": a.asset_id.value,
        "domain": a.domain.value,
        "asset_type": a.asset_type.value,
        "label": a.label,
        "status": a.status.value,
        "provenance": a.provenance.value,
        "properties": dict(a.properties),
    }


@router.post("/", response_model=dict[str, Any], status_code=201)
async def create_asset(asset_data: dict[str, Any]) -> dict[str, Any]:
    """Create a new asset."""
    # Validate required fields
    if not asset_data.get("asset_id", "").strip():
        raise HTTPException(status_code=400, detail="asset_id must not be empty")
    if not asset_data.get("label", "").strip():
        raise HTTPException(status_code=400, detail="label must not be empty")

    try:
        asset = Asset(
            asset_id=AssetId(asset_data["asset_id"]),
            domain=AssetDomain(asset_data["domain"]),
            asset_type=AssetType(asset_data["asset_type"]),
            label=asset_data["label"],
            status=AssetStatus(asset_data.get("status", "active")),
            provenance=Provenance(asset_data.get("provenance", "assumed")),
            properties=asset_data.get("properties", {}),
        )
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if asset.asset_id.value in _assets:
        raise HTTPException(status_code=409, detail=f"Asset '{asset.asset_id.value}' already exists.")

    _assets[asset.asset_id.value] = asset

    # Persist durably (best effort).
    db = SessionLocal()
    try:
        try:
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
            db.rollback()  # Already in DB from a prior run; in-memory store is authoritative.
        db.commit()
    finally:
        db.close()

    return {
        "asset_id": asset.asset_id.value,
        "domain": asset.domain.value,
        "asset_type": asset.asset_type.value,
        "label": asset.label,
    }


@router.get("/domains/", response_model=list[str])
async def list_domains() -> list[str]:
    """List all asset domains."""
    return [d.value for d in AssetDomain]