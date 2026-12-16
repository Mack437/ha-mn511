"""Tests for MN 511 parsing/filtering (standalone, no HA needed).

Fixtures are trimmed real responses from api-511x-mn.carsprogram.org
(captured 2026-12-16): 6 nearest cameras to St. Louis Park + one
still-only camera + one far camera; 5 nearest plows + one far plow.
"""
import json
import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).parent.parent / "custom_components" / "mn511")
)
import api  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
HOME = (44.95, -93.35)  # approx St. Louis Park, MN


def load(name):
    return json.loads((FIXTURES / name).read_text())


def test_parse_cameras_real_fixture():
    cameras = api.parse_cameras(load("cameras.json"))
    assert len(cameras) == 8
    for cam in cameras:
        assert cam.camera_id and cam.name
        assert 43 < cam.latitude < 49.5
        assert -97.5 < cam.longitude < -89
        assert cam.stream_url or cam.still_url
    live = [c for c in cameras if c.stream_url]
    assert live, "expected HLS streams"
    assert all(".m3u8" in c.stream_url for c in live)
    still_only = [c for c in cameras if not c.stream_url]
    assert still_only and all(c.still_url for c in still_only)


def test_nearest_cameras_radius_and_limit():
    cameras = api.parse_cameras(load("cameras.json"))
    near = api.nearest(cameras, *HOME, radius_km=8, limit=12)
    assert near
    assert all(c.distance_km <= 8 for c in near)
    assert [c.distance_km for c in near] == sorted(c.distance_km for c in near)
    assert len(api.nearest(cameras, *HOME, radius_km=8, limit=3)) == 3
    # Far fixture camera is excluded by radius
    assert len(near) < len(cameras)


def test_parse_plows_real_fixture():
    plows = api.parse_plows(load("avl.json"))
    assert len(plows) == 6
    for plow in plows:
        assert plow.plow_id and plow.vehicle_name
        assert plow.image_url and plow.image_url.startswith("https://")
        assert plow.heading_degrees in api.HEADING_DEGREES.values()
        assert plow.route


def test_nearest_plows():
    plows = api.parse_plows(load("avl.json"))
    near = api.nearest(plows, *HOME, radius_km=8, limit=10)
    assert near and all(p.distance_km <= 8 for p in near)
    assert near[0].distance_km < 3  # nearest fixture plow ~2.1 km


def test_haversine():
    assert api.haversine_km(44.95, -93.35, 44.95, -93.35) == 0
    # Minneapolis to St. Paul ~13 km
    d = api.haversine_km(44.978, -93.265, 44.944, -93.093)
    assert 12 < d < 15


def test_is_snowing():
    assert api.is_snowing("snowy")
    assert api.is_snowing("snowy-rainy")
    assert not api.is_snowing("sunny")
    assert not api.is_snowing(None)
    assert api.is_snowing("cloudy", [{"condition": "snowy"}])
    # Snow far in the forecast does not trigger fast polling
    forecast = [{"condition": "sunny"}] * 5 + [{"condition": "snowy"}]
    assert not api.is_snowing("sunny", forecast)


def test_parse_garbage():
    assert api.parse_cameras(None) == []
    assert api.parse_cameras({"features": [{"properties": {}}]}) == []
    assert api.parse_plows({"healthy": True}) == []
