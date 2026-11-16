"""Asset routes.

Endpoints for listing and inspecting infrastructure assets from the
canonical domain model.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from inframesh.domain.asset import Asset, AssetDomain, AssetStatus, AssetType
from inframesh.domain.ids import AssetId
from inframesh.persistence.database import SessionLocal
from inframesh.persistence.repository import (
    create_asset as repo_create_asset,
    get_asset as repo_get_asset,
    list_assets as repo_list_assets,
)

router = APIRouter()


@router.get("/", response_model=list[dict[str, Any]])
async def list_assets(
    domain: AssetDomain | None = None,
) -> list[dict[str, Any]]:
    """List all assets, optionally filtered by domain."""
    db = SessionLocal()
    try:
        assets = repo_list_assets(db, domain=domain)
    finally:
        db.close()
    return [
        {
            "asset_id": a.asset_id,
            "domain": a.domain,
            "asset_type": a.asset_type,
            "label": a.label,
            "status": a.status,
            "provenance": a.provenance,
        }
        for a in assets
    ]


@router.get("/{asset_id}", response_model=dict[str, Any])
async def get_asset(asset_id: str) -> dict[str, Any]:
    """Get a specific asset by ID."""
    db = SessionLocal()
    try:
        a = repo_get_asset(db, asset_id)
    finally:
        db.close()
    if a is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    return {
        "asset_id": a.asset_id,
        "domain": a.domain,
        "asset_type": a.asset_type,
        "label": a.label,
        "status": a.status,
        "provenance": a.provenance,
        "properties": dict(a.properties),
    }


@router.post("/", response_model=dict[str, Any], status_code=201)
async def create_asset(asset_data: dict[str, Any]) -> dict[str, Any]:
    """Create a new asset."""
    from inframesh.domain.provenance import Provenance
    from inframesh.domain.units import Quantity, Unit  # noqa: F401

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

    db = SessionLocal()
    try:
        existing = repo_get_asset(db, asset.asset_id.value)
        if existing is not None:
            return {
                "asset_id": existing.asset_id,
                "domain": existing.domain,
                "asset_type": existing.asset_type,
                "label": existing.label,
            }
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
