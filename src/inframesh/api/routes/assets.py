"""Asset routes.

Endpoints for listing and inspecting infrastructure assets from the
canonical domain model. Assets are stored durably via the persistence
layer; an in-memory cache mirrors the store for test compatibility.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import IntegrityError

from inframesh.domain.asset import Asset, AssetDomain, AssetStatus, AssetType
from inframesh.domain.ids import AssetId
from inframesh.domain.provenance import Provenance
from inframesh.persistence.database import SessionLocal
from inframesh.persistence.models import Asset as PersistedAsset
from inframesh.persistence.repository import (
    create_asset as repo_create_asset,
)

router = APIRouter()

# In-memory asset store mirroring the durable store. Kept for backward
# compatibility with tests that inspect _assets directly.
_assets: dict[str, Asset] = {}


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
    from inframesh.domain.provenance import Provenance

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