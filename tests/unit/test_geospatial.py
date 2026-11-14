from inframesh.domain.geospatial import (
    is_valid_coordinate,
    is_valid_crs,
    is_valid_feature,
    is_valid_feature_collection,
    is_valid_geojson,
    is_valid_geometry,
    parse_geojson,
    validate_crs,
    validate_geojson,
)


def test_is_valid_coordinate_wgs84():
    assert is_valid_coordinate(-74.0, 40.7, "EPSG:4326") is True
    assert is_valid_coordinate(0.0, 0.0, "EPSG:4326") is True
    assert is_valid_coordinate(180.0, 90.0, "EPSG:4326") is True
    assert is_valid_coordinate(-180.0, -90.0, "EPSG:4326") is True
    assert is_valid_coordinate(200.0, 40.7, "EPSG:4326") is False
    assert is_valid_coordinate(0.0, 100.0, "EPSG:4326") is False
    assert is_valid_coordinate(float("nan"), 40.7) is False
    assert is_valid_coordinate(float("inf"), 40.7) is False


def test_is_valid_coordinate_other_crs():
    assert is_valid_coordinate(100000.0, 200000.0, "EPSG:3857") is True


def test_is_valid_geometry_point():
    pt = {"type": "Point", "coordinates": [-74.0, 40.7]}
    assert is_valid_geometry(pt) is True


def test_is_valid_geometry_invalid_type():
    assert is_valid_geometry({"type": "Invalid", "coordinates": []}) is False


def test_is_valid_geometry_no_coordinates():
    assert is_valid_geometry({"type": "Point"}) is False


def test_is_valid_feature():
    pt = {"type": "Point", "coordinates": [-74.0, 40.7]}
    feat = {"type": "Feature", "geometry": pt, "properties": {"name": "test"}}
    assert is_valid_feature(feat) is True

    feat_no_geom = {"type": "Feature", "geometry": None, "properties": {}}
    assert is_valid_feature(feat_no_geom) is True


def test_is_valid_feature_collection():
    pt = {"type": "Point", "coordinates": [-74.0, 40.7]}
    feat = {"type": "Feature", "geometry": pt, "properties": {"name": "test"}}
    fc = {"type": "FeatureCollection", "features": [feat]}
    assert is_valid_feature_collection(fc) is True
    assert is_valid_geojson(fc) is True


def test_parse_geojson():
    obj = parse_geojson('{"type": "Point", "coordinates": [0, 0]}')
    assert obj["type"] == "Point"
    assert obj["coordinates"] == [0, 0]


def test_validate_geojson():
    result = validate_geojson('{"type": "Point", "coordinates": [0, 0]}')
    assert result["type"] == "Point"

    try:
        validate_geojson("not json")
        assert False, "should have raised"
    except ValueError:
        pass

    try:
        validate_geojson('{"type": "Invalid"}')
        assert False, "should have raised"
    except ValueError:
        pass


def test_is_valid_crs():
    assert is_valid_crs("EPSG:4326") is True
    assert is_valid_crs("EPSG:3857") is True
    assert is_valid_crs("EPSG:99999") is False
    assert is_valid_crs(None) is False


def test_validate_crs():
    assert validate_crs("EPSG:4326") == "EPSG:4326"
    try:
        validate_crs("EPSG:99999")
        assert False, "should have raised"
    except ValueError:
        pass
