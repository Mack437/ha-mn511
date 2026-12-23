# MN 511 for Home Assistant

Nearby MnDOT traffic cameras — **live HLS streams** — plus snowplow
trackers that move on the map when it snows, like Here Comes The Bus.

- Finds the nearest 511 cameras to your home (configurable radius,
  default 8 km, max 12) and creates a live `camera` entity for each,
  plus a `geo_location` entity so each camera is pinned on the map
  where it actually is.
- Tracks active snowplows near you as GPS `device_tracker` entities
  (heading, route, distance, and the plow's own camera image), so they
  move across map cards as they work. Each plow also gets a `camera`
  entity carrying its plow-cam still, so clicking its map marker opens
  the image large instead of a History/Activity sheet.
- **Snow mode:** when your weather entity reports snow (current
  condition or near-term forecast), plow locations poll every **5
  seconds** (configurable). Otherwise every 60 seconds. A
  `switch.mn_511_force_snow_mode` forces fast polling for testing.

## Honest update cadence

The 5-second poll hits MnDOT's tiny `/avl/hash` endpoint and only
downloads the full plow list when the data actually changes, so it
stays polite. The source itself batches updates: observed 2026-12-16,
the hash was unchanged over 40 s and the median plow report was ~4
minutes old (the 511mn.org site itself polls plows every 30 s). So
pins move in steps every minute or few, not smoothly every 5 seconds —
5 s polling just means you see each new batch almost immediately.
Plow data has heading (compass string) but no speed.

## Entities

All grouped under one **MN 511** device:

- `camera.mn_511_<intersection>` — live HLS stream + still image.
  Attributes: latitude/longitude, `distance_km`, route, still URL.
- `geo_location.mn_511_<intersection>` — map pin at the camera's real
  location, with the camera still as its marker picture; state is
  distance from home in km.
- `device_tracker.mn_511_plow_<route>_<id>` — one per active plow in
  radius; attributes include heading, route, `distance_km`, and
  `image_url` (plow-cam still).
- `camera.mn_511_plow_<route>_<id>` — the same plow as a still-image
  camera (no stream; the source publishes stills only), pinned at the
  plow via latitude/longitude attributes. Put these on the map so a
  marker click opens the plow-cam image.

Plow selection uses hysteresis (incumbents get a small distance bonus
and a 1.25× retention radius) and a disappeared plow keeps its
last-known data for 15 minutes, marked `stale: true` in attributes, so
brief feed gaps don't flip entities unavailable. Dynamic entities
whose id stays absent for 30 minutes are removed from Home Assistant
and the entity registry, so unavailable entities don't accumulate.
- `sensor.mn_511_nearest_plow` — distance to nearest plow (km).
- `sensor.mn_511_active_plows_nearby` — plow count in radius
  (statewide count in attributes).
- `binary_sensor.mn_511_snow_mode`, `binary_sensor.mn_511_plow_nearby`
- `switch.mn_511_force_snow_mode`

## Camera view: Live vs Auto

Config option **Camera view**, default **Live**: camera entities
advertise a stream, and dashboard cards set to `camera_view: live`
play the HLS feed. **Warning:** many simultaneous Live streams are
heavy — 8 at once previously strained the host this was built for. If
the dashboard feels slow, switch the option to **Auto** (stills only,
no stream feature) or set individual cards to `camera_view: auto`.

## Install

HACS custom repository (once published) or manual:

1. Copy `custom_components/mn511` into your HA `config/custom_components/`
   (or HACS → Custom repositories → add this repo, type Integration,
   download "MN 511").
2. Restart Home Assistant.
3. Settings → Devices & services → Add Integration → **MN 511**.
   Location defaults to your HA home location; adjust radius, counts,
   weather entity, and poll intervals as needed. All settings can be
   changed later via the integration's Configure (options) dialog.

## Security dashboard snippet

Integrations can't edit dashboards, so paste this into a Security view
(adjust entity ids to yours — check Settings → Devices → MN 511).

Recommended: the HACS **ha-map-card** (nathan-gs/ha-map-card), because
the built-in map card clusters nearby markers by default — the cluster
"spiderfy" spreads co-located cameras (e.g. the three Cedar Lake Rd
cameras) away from their real positions — and it can't size markers.
With clustering off, 64 px thumbnail markers, and wildcard plow
cameras, pins sit where the cameras/plows actually are and a plow
click opens its image:

```yaml
title: Security
path: security
cards:
  - type: custom:map-card
    title: MN 511 — cameras & plows
    cluster_markers: false
    focus_entity: zone.home
    zoom: 12
    entities:
      - zone.home
      - entity: camera.mn_511_plow_*
        display: marker
        size: 64
    geo_location_sources:
      - source: mn511_camera
        display: marker
        size: 64
  - type: entities
    title: Snowplows
    entities:
      - sensor.mn_511_nearest_plow
      - sensor.mn_511_active_plows_nearby
      - binary_sensor.mn_511_snow_mode
      - switch.mn_511_force_snow_mode
  - type: grid
    columns: 2
    square: false
    cards:
      - type: picture-glance
        title: T.H.100 @ Minnetonka Blvd
        camera_image: camera.mn_511_t_h_100_sb_minnetonka_blvd_eb
        camera_view: live   # or auto for stills
        entities: []
      # repeat per camera
```

Built-in alternative: the core `map` card with `cluster: false` stops
the spiderfy offset, but markers stay the default size and plow
cameras must be listed one by one (no wildcards):

```yaml
  - type: map
    title: MN 511 — cameras & plows
    cluster: false
    geo_location_sources:
      - mn511_camera
    entities:
      - zone.home
      # add camera.mn_511_plow_* entities here as they appear
    default_zoom: 12
```

## Data sources

Public endpoints the 511mn.org site itself calls (Castle Rock CARS
program): `https://api-511x-mn.carsprogram.org/cameras/map-features`,
`/avl/map-features`, `/avl/hash`. Camera HLS:
`video.dot.state.mn.us/public/<ID>.stream/playlist.m3u8`; stills:
`public.carsprogram.org/cameras/MN/<ID>`; plow-cam images on S3.
Cameras refresh every 5 minutes; plows per poll settings above.
Requests identify as `ha-mn511` and back off on errors.

## Migrating from manual `camera.511_*` entities

This integration's entities are `camera.mn_511_*` and don't clash with
hand-made Generic Camera entities (`camera.511_i_394_eb_us_169`, etc.).
Once the new cameras look right on your dashboard, delete the old
Generic Camera config entries and swap card entity ids. Note the
nearest-12 set may differ from a hand-picked list — raise the radius /
max cameras, or keep a manual entity for a specific far camera.
