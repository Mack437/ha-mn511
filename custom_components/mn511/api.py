"""Pure parsing/filtering logic for MN 511 data (no HA imports).

Data sources are the public endpoints the 511mn.org site itself calls
(Castle Rock CARS program, api-511x-mn.carsprogram.org):

- GET /cameras/map-features -> GeoJSON features, one per traffic camera,
  properties.views[] with HLS stream (type WMP) and/or still image.
- GET /avl/map-features     -> GeoJSON features, one per active snowplow
  ("AVL"), with lat/lon, headingString, route and a plow-cam image URL.
- GET /avl/hash             -> {"hash": ...}; changes only when the plow
  payload changes, so fast polling can hit this tiny endpoint and fetch
  the full payload only on change.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

API_BASE = "https://api-511x-mn.carsprogram.org"
CAMERAS_URL = f"{API_BASE}/cameras/map-features"
PLOWS_URL = f"{API_BASE}/avl/map-features"
PLOW_HASH_URL = f"{API_BASE}/avl/hash"

USER_AGENT = "ha-mn511/0.1.0 (Home Assistant custom integration)"

HEADING_DEGREES = {
    "north": 0,
    "northeast": 45,
    "east": 90,
    "southeast": 135,
    "south": 180,
    "southwest": 225,
    "west": 270,
    "northwest": 315,
}

# HA weather conditions that mean snow is falling / imminent.
SNOW_CONDITIONS = {"snowy", "snowy-rainy", "hail"}


@dataclass
class MnCamera:
    camera_id: str
    name: str
    latitude: float
    longitude: float
    route: str | None = None
    city_reference: str | None = None
    stream_url: str | None = None  # HLS playlist (live)
    still_url: str | None = None
    distance_km: float | None = None


@dataclass
class MnPlow:
    plow_id: str
    vehicle_name: str
    latitude: float
    longitude: float
    route: str | None = None
    heading: str | None = None
    heading_degrees: int | None = None
    description: str | None = None
    image_url: str | None = None  # plow-cam still, refreshed by source
    updated_ms: int | None = None
    distance_km: float | None = None
    # True when this is last-known data retained through a brief feed /
    # radius gap (see retain_stale_plows); the pin may be minutes old.
    stale: bool = False
    extra: dict = field(default_factory=dict)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0
    p = math.radians
    a = (
        math.sin(p(lat2 - lat1) / 2) ** 2
        + math.cos(p(lat1)) * math.cos(p(lat2)) * math.sin(p(lon2 - lon1) / 2) ** 2
    )
    return 2 * radius * math.asin(math.sqrt(a))


def _features(payload) -> list:
    if isinstance(payload, dict):
        feats = payload.get("features")
        if isinstance(feats, list):
            return feats
    if isinstance(payload, list):
        return payload
    return []


def parse_cameras(payload) -> list[MnCamera]:
    """Parse /cameras/map-features GeoJSON into MnCamera objects."""
    cameras: list[MnCamera] = []
    for feat in _features(payload):
        props = feat.get("properties") or {}
        if props.get("public") is False:
            continue
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        loc = props.get("location") or {}
        if len(coords) >= 2:
            lon, lat = coords[0], coords[1]
        else:
            lat, lon = loc.get("latitude"), loc.get("longitude")
        if lat is None or lon is None or props.get("id") is None:
            continue
        stream_url = None
        still_url = None
        for view in props.get("views") or []:
            url = view.get("url")
            if view.get("type") == "WMP" and url and ".m3u8" in url:
                stream_url = stream_url or url
                still_url = still_url or view.get("videoPreviewUrl")
            elif view.get("type") == "STILL_IMAGE" and url:
                still_url = still_url or url
            elif url and ".m3u8" in url:
                stream_url = stream_url or url
                still_url = still_url or view.get("videoPreviewUrl")
            elif url:
                still_url = still_url or url
        if not stream_url and not still_url:
            continue
        cameras.append(
            MnCamera(
                camera_id=str(props["id"]),
                name=props.get("name") or props.get("tooltip") or f"Camera {props['id']}",
                latitude=float(lat),
                longitude=float(lon),
                route=props.get("route") or loc.get("routeId"),
                city_reference=loc.get("cityReference"),
                stream_url=stream_url,
                still_url=still_url,
            )
        )
    return cameras


def parse_plows(payload) -> list[MnPlow]:
    """Parse /avl/map-features GeoJSON into MnPlow objects."""
    plows: list[MnPlow] = []
    for feat in _features(payload):
        props = feat.get("properties") or {}
        lat, lon = props.get("latitude"), props.get("longitude")
        if lat is None or lon is None:
            coords = (feat.get("geometry") or {}).get("coordinates") or []
            if len(coords) >= 2:
                lon, lat = coords[0], coords[1]
        if lat is None or lon is None or not props.get("id"):
            continue
        heading = props.get("headingString")
        image_url = props.get("imageRef")
        if not image_url:
            views = props.get("views") or []
            if views:
                image_url = views[0].get("url") or views[0].get("videoPreviewUrl")
        plows.append(
            MnPlow(
                plow_id=str(props["id"]),
                vehicle_name=str(props.get("vehicleName") or props["id"]),
                latitude=float(lat),
                longitude=float(lon),
                route=props.get("route") or props.get("routeDesignator"),
                heading=heading,
                heading_degrees=HEADING_DEGREES.get((heading or "").strip().lower()),
                description=props.get("description"),
                image_url=image_url,
                updated_ms=props.get("updated") or props.get("timestamp"),
            )
        )
    return plows


def nearest(items, latitude: float, longitude: float, radius_km: float, limit: int):
    """Annotate distance_km, keep those within radius, nearest first."""
    within = []
    for item in items:
        item.distance_km = haversine_km(
            latitude, longitude, item.latitude, item.longitude
        )
        if item.distance_km <= radius_km:
            within.append(item)
    within.sort(key=lambda i: i.distance_km)
    return within[:limit] if limit else within


def is_snowing(condition: str | None, forecast: list | None = None) -> bool:
    """True if current condition or near-term forecast means snow.

    forecast: list of dicts with a "condition" key (HA weather forecast
    format). Only the first few entries count, so snow tomorrow does not
    trigger fast polling today.
    """
    if condition and condition.strip().lower() in SNOW_CONDITIONS:
        return True
    for entry in (forecast or [])[:4]:
        cond = (entry or {}).get("condition")
        if cond and str(cond).strip().lower() in SNOW_CONDITIONS:
            return True
    return False


# --- Plow selection hysteresis + retention (anti-flap) ---------------------
#
# The nearest-N set churns at its boundary: a plow that drops out for one
# batch flips its entities unavailable, then back. Two defences:
# 1. select_plows gives previously selected plows an effective-distance
#    bonus and a slightly larger retention radius, so a marginally nearer
#    newcomer does not evict an incumbent.
# 2. retain_stale_plows keeps last-known data for a disappeared plow for a
#    grace period, marked stale, so brief feed gaps don't flip state.

PLOW_RETAIN_RADIUS_FACTOR = 1.25
PLOW_HYSTERESIS_FACTOR = 0.75


def select_plows(
    plows,
    latitude: float,
    longitude: float,
    radius_km: float,
    limit: int,
    previous_ids=(),
    retain_radius_factor: float = PLOW_RETAIN_RADIUS_FACTOR,
    hysteresis_factor: float = PLOW_HYSTERESIS_FACTOR,
):
    """Pick up to ``limit`` plows near a point, favouring incumbents.

    Annotates ``distance_km`` on every plow (so callers can inspect the
    full feed afterwards). A plow is a candidate if it is within
    ``radius_km``, or it was previously selected and is within
    ``radius_km * retain_radius_factor``. Candidates are ranked by
    effective distance: incumbents count as ``hysteresis_factor`` times
    their real distance. The returned list is sorted by real distance.
    """
    previous = set(previous_ids or ())
    candidates = []
    for plow in plows:
        plow.distance_km = haversine_km(
            latitude, longitude, plow.latitude, plow.longitude
        )
        incumbent = plow.plow_id in previous
        if plow.distance_km <= radius_km or (
            incumbent and plow.distance_km <= radius_km * retain_radius_factor
        ):
            effective = plow.distance_km * (
                hysteresis_factor if incumbent else 1.0
            )
            candidates.append((effective, plow.distance_km, plow))
    candidates.sort(key=lambda item: (item[0], item[1]))
    selected = [plow for _, _, plow in candidates[:limit]] if limit else [
        plow for _, _, plow in candidates
    ]
    selected.sort(key=lambda plow: plow.distance_km)
    return selected


def retain_stale_plows(
    selected,
    last_known: dict,
    last_seen: dict,
    now: float,
    grace_seconds: float,
    exclude_ids=(),
):
    """Last-known copies of disappeared plows still within the grace period.

    ``last_known`` maps plow_id -> MnPlow as last freshly selected;
    ``last_seen`` maps plow_id -> monotonic timestamp of that selection.
    Plows in ``selected`` or ``exclude_ids`` are not retained (exclude_ids
    is for plows still present in the feed near enough that hysteresis
    alone should decide — retaining them would defeat the max count).
    Returned copies are marked ``stale=True``; originals are not mutated.
    """
    selected_ids = {plow.plow_id for plow in selected}
    excluded = set(exclude_ids or ())
    retained = []
    for plow_id, plow in last_known.items():
        if plow_id in selected_ids or plow_id in excluded:
            continue
        seen_at = last_seen.get(plow_id)
        if seen_at is None or now - seen_at > grace_seconds:
            continue
        retained.append(replace(plow, stale=True))
    retained.sort(key=lambda plow: plow.distance_km or 0.0)
    return retained
