"""Geospatial validation helpers.

Provides validation for GeoJSON structures, coordinate reference systems
(CRS), and coordinate bounds. All functions are pure and work on Python
native data structures; no external geospatial libraries are required.

Design rules:
* GeoJSON is validated per RFC 7946 structure (no external library needed).
* Coordinates are validated for valid latitude/longitude ranges when the
  CRS is WGS84 (EPSG:4326).
* All functions raise ``ValueError`` on invalid input; none silently
  coerce or repair invalid data.
"""

from __future__ import annotations

import json
import math
from typing import Any


# Valid GeoJSON geometry types per RFC 7946.
VALID_GEOMETRY_TYPES = frozenset(
    {
        "Point",
        "MultiPoint",
        "LineString",
        "MultiLineString",
        "Polygon",
        "MultiPolygon",
        "GeometryCollection",
    }
)

# Valid GeoJSON object types per RFC 7946.
VALID_GEOJSON_TYPES = frozenset(
    {
        "Feature",
        "FeatureCollection",
        "GeometryCollection",
    }
).union(VALID_GEOMETRY_TYPES)

# Valid coordinate reference system identifiers (commonly used).
VALID_CRS_IDS = frozenset(
    {
        "EPSG:4326",   # WGS 84 (lat/lon)
        "EPSG:4258",   # ETRS89 (lat/lon)
        "EPSG:3857",   # Web Mercator
        "EPSG:32643",  # UTM zone 43N (Pune, India)
        "urn:ogc:def:crs:EPSG::4326",
    }
)

# Valid latitude/longitude bounds (degrees) for WGS84/EPSG:4326.
LAT_MIN = -90.0
LAT_MAX = 90.0
LON_MIN = -180.0
LON_MAX = 180.0


def is_valid_coordinate(
    lon: float, lat: float, crs: str = "EPSG:4326"
) -> bool:
    """Return True if ``(lon, lat)`` is a valid coordinate for the given CRS.

    For EPSG:4326 (WGS 84), longitude must be in [-180, 180] and latitude
    in [-90, 90]. Other CRSs are accepted without range validation (the
    caller is responsible for knowing their valid extent).

    Args:
        lon: longitude (or easting for projected CRSs).
        lat: latitude (or northing for projected CRSs).
        crs: coordinate reference system identifier.

    Returns:
        True if the coordinate is valid for the CRS.
    """
    if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
        return False
    if math.isnan(lon) or math.isnan(lat) or math.isinf(lon) or math.isinf(lat):
        return False

    if crs in ("EPSG:4326", "EPSG:4258", "urn:ogc:def:crs:EPSG::4326"):
        return LON_MIN <= lon <= LON_MAX and LAT_MIN <= lat <= LAT_MAX

    # For other CRSs (e.g. projected), accept any finite values.
    return True


def is_valid_geometry(geometry: Any) -> bool:
    """Return True if ``geometry`` is a valid GeoJSON geometry object.

    Validates per RFC 7946:
    * ``type`` must be a valid GeoJSON geometry type.
    * ``coordinates`` must be present and non-empty.
    * Coordinate values must be finite numbers within valid ranges for
      EPSG:4326 (when no CRS is specified, WGS84 is assumed).

    Args:
        geometry: candidate geometry object (dict or JSON-serializable).

    Returns:
        True if the geometry is valid.
    """
    if not isinstance(geometry, dict):
        return False

    geom_type = geometry.get("type")
    if geom_type not in VALID_GEOMETRY_TYPES:
        return False

    coordinates = geometry.get("coordinates")
    if coordinates is None:
        return False

    return _is_valid_coordinate_structure(coordinates)


def _is_valid_coordinate_structure(coords: Any) -> bool:
    """Recursively validate a GeoJSON coordinates structure."""
    if isinstance(coords, list):
        if len(coords) == 0:
            return False
        # A coordinate pair: [lon, lat]
        if len(coords) == 2 and all(
            isinstance(c, (int, float)) for c in coords
        ):
            lon, lat = coords[0], coords[1]
            return is_valid_coordinate(lon, lat)
        # A nested structure (array of coordinates or arrays)
        return all(_is_valid_coordinate_structure(c) for c in coords)
    return False


def is_valid_feature(feature: Any) -> bool:
    """Return True if ``feature`` is a valid GeoJSON Feature object.

    Validates per RFC 7946:
    * ``type`` must be "Feature".
    * ``geometry`` must be a valid geometry object or None.
    * ``properties`` must be an object (dict) if present.

    Args:
        feature: candidate feature object.

    Returns:
        True if the feature is valid.
    """
    if not isinstance(feature, dict):
        return False

    if feature.get("type") != "Feature":
        return False

    geometry = feature.get("geometry")
    if geometry is not None and not is_valid_geometry(geometry):
        return False

    properties = feature.get("properties")
    if properties is not None and not isinstance(properties, dict):
        return False

    return True


def is_valid_feature_collection(fc: Any) -> bool:
    """Return True if ``fc`` is a valid GeoJSON FeatureCollection object.

    Validates per RFC 7946:
    * ``type`` must be "FeatureCollection".
    * ``features`` must be a list of valid Feature objects.

    Args:
        fc: candidate FeatureCollection object.

    Returns:
        True if the FeatureCollection is valid.
    """
    if not isinstance(fc, dict):
        return False

    if fc.get("type") != "FeatureCollection":
        return False

    features = fc.get("features")
    if features is None:
        return False
    if not isinstance(features, list):
        return False

    return all(is_valid_feature(f) for f in features)


def is_valid_geojson(obj: Any) -> bool:
    """Return True if ``obj`` is a valid GeoJSON object.

    Accepts Feature, FeatureCollection, or Geometry objects per RFC 7946.

    Args:
        obj: candidate GeoJSON object.

    Returns:
        True if the object is valid GeoJSON.
    """
    if isinstance(obj, dict):
        obj_type = obj.get("type")
        if obj_type == "Feature":
            return is_valid_feature(obj)
        if obj_type == "FeatureCollection":
            return is_valid_feature_collection(obj)
        if obj_type in VALID_GEOMETRY_TYPES:
            return is_valid_geometry(obj)
    return False


def parse_geojson(text: str) -> Any:
    """Parse a JSON string into a Python object.

    Args:
        text: JSON-encoded GeoJSON text.

    Returns:
        Parsed Python object (dict or list).

    Raises:
        ValueError: if the text is not valid JSON.
    """
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid GeoJSON JSON: {exc}") from exc


def validate_geojson(text: str) -> Any:
    """Parse and validate a GeoJSON string.

    Args:
        text: JSON-encoded GeoJSON text.

    Returns:
        Parsed Python object (dict) if valid.

    Raises:
        ValueError: if the text is not valid JSON or not valid GeoJSON.
    """
    obj = parse_geojson(text)
    if not is_valid_geojson(obj):
        raise ValueError("Invalid GeoJSON object")
    return obj


def is_valid_crs(crs: Any) -> bool:
    """Return True if ``crs`` is a recognized coordinate reference system.

    Accepts EPSG codes (e.g. "EPSG:4326") and URN forms
    (e.g. "urn:ogc:def:crs:EPSG::4326").

    Args:
        crs: CRS identifier string.

    Returns:
        True if the CRS is recognized.
    """
    if not isinstance(crs, str):
        return False
    return crs in VALID_CRS_IDS


def validate_crs(crs: Any) -> str:
    """Validate and return a CRS identifier.

    Args:
        crs: CRS identifier string.

    Returns:
        The validated CRS identifier.

    Raises:
        ValueError: if the CRS is not recognized.
    """
    if not is_valid_crs(crs):
        raise ValueError(f"Unsupported CRS: {crs!r}")
    return crs
