"""Map asset API contract tests.

These tests run in a fresh subprocess with a new SQLite database so the
FastAPI lifespan and asset routes are exercised against an isolated clean
install. The general asset-list contract is checked alongside the new map
response to guard backward compatibility.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPOSITORY_ROOT / "src"


def test_map_assets_contract_uses_isolated_database(tmp_path: Path) -> None:
    """The map endpoint returns real, validated coordinates only."""
    database_path = tmp_path / "map_assets.db"
    env = os.environ.copy()
    env["INFRAMESH_DATABASE_URL"] = "sqlite:///" + database_path.as_posix()
    existing_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        str(SRC_DIR)
        if not existing_pythonpath
        else os.pathsep.join([str(SRC_DIR), existing_pythonpath])
    )

    script = """
from fastapi.testclient import TestClient

from inframesh.api.main import app
from inframesh.api.routes.assets import _assets

LIST_KEYS = {
    "asset_id", "domain", "asset_type", "label", "status", "provenance",
}
MAP_KEYS = LIST_KEYS | {"latitude", "longitude", "crs"}

with TestClient(app) as client:
    _assets.clear()
    payloads = [
        {
            "asset_id": "asset:map:east",
            "domain": "transport",
            "asset_type": "road_node",
            "label": "East node",
            "status": "active",
            "provenance": "synthetic",
            "properties": {"latitude": 18.52, "longitude": 73.85},
        },
        {
            "asset_id": "asset:map:west",
            "domain": "transport",
            "asset_type": "road_node",
            "label": "West node",
            "status": "active",
            "provenance": "synthetic",
            "properties": {"latitude": 18.54, "longitude": 73.87},
        },
        {
            "asset_id": "asset:map:no_geo",
            "domain": "power",
            "asset_type": "bus",
            "label": "No geography",
            "status": "active",
            "provenance": "synthetic",
            "properties": {"nominal_voltage_kv": 132.0},
        },
        {
            "asset_id": "asset:map:partial",
            "domain": "transport",
            "asset_type": "road_node",
            "label": "Partial coordinates",
            "status": "active",
            "provenance": "synthetic",
            "properties": {"longitude": 73.86},
        },
        {
            "asset_id": "asset:map:invalid",
            "domain": "transport",
            "asset_type": "road_node",
            "label": "Invalid coordinates",
            "status": "active",
            "provenance": "synthetic",
            "properties": {"latitude": 999.0, "longitude": 73.86},
        },
        {
            "asset_id": "asset:18.99:73.99",
            "domain": "transport",
            "asset_type": "road_node",
            "label": "Coordinates only in ID",
            "status": "active",
            "provenance": "synthetic",
            "properties": {},
        },
    ]

    for payload in payloads:
        created = client.post("/api/v1/assets/", json=payload)
        assert created.status_code == 201, created.text

    listed = client.get("/api/v1/assets/")
    assert listed.status_code == 200
    listed_json = listed.json()
    assert len(listed_json) == len(payloads)
    assert all(set(asset) == LIST_KEYS for asset in listed_json)

    response = client.get("/api/v1/assets/map")
    assert response.status_code == 200
    mapped = {asset["asset_id"]: asset for asset in response.json()}
    assert set(mapped) == {payload["asset_id"] for payload in payloads}
    assert all(set(asset) == MAP_KEYS for asset in mapped.values())

    east = mapped["asset:map:east"]
    west = mapped["asset:map:west"]
    assert (east["latitude"], east["longitude"], east["crs"]) == (
        18.52,
        73.85,
        "EPSG:4326",
    )
    assert (west["latitude"], west["longitude"], west["crs"]) == (
        18.54,
        73.87,
        "EPSG:4326",
    )

    for asset_id in (
        "asset:map:no_geo",
        "asset:map:partial",
        "asset:map:invalid",
        "asset:18.99:73.99",
    ):
        asset = mapped[asset_id]
        assert asset["latitude"] is None
        assert asset["longitude"] is None
        assert asset["crs"] is None

print("MAP_API_CONTRACT_OK")
"""

    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPOSITORY_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "MAP_API_CONTRACT_OK" in result.stdout
