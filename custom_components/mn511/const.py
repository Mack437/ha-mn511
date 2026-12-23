"""Constants for the MN 511 integration."""

DOMAIN = "mn511"

CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_RADIUS_KM = "radius_km"
CONF_MAX_CAMERAS = "max_cameras"
CONF_MAX_PLOWS = "max_plows"
CONF_WEATHER_ENTITY = "weather_entity"
CONF_CAMERA_VIEW = "camera_view"
CONF_SNOW_POLL_SECONDS = "snow_poll_seconds"
CONF_POLL_SECONDS = "poll_seconds"

CAMERA_VIEW_LIVE = "live"
CAMERA_VIEW_AUTO = "auto"

DEFAULT_RADIUS_KM = 8.0
DEFAULT_MAX_CAMERAS = 12
DEFAULT_MAX_PLOWS = 10
DEFAULT_WEATHER_ENTITY = "weather.home"
DEFAULT_CAMERA_VIEW = CAMERA_VIEW_LIVE
# Snow mode: poll the tiny /avl/hash endpoint this often and fetch the
# full plow payload only when the hash changes. The source itself
# batches updates (observed unchanged over 40s; median plow report age
# ~4 min), so faster polling mainly cuts detection lag, politely.
DEFAULT_SNOW_POLL_SECONDS = 5
DEFAULT_POLL_SECONDS = 60
CAMERA_REFRESH_SECONDS = 300

# Anti-flap / cleanup tuning (not user options):
# - A plow that disappears from the feed (or leaves the radius) keeps its
#   last-known data, marked stale, for this long before its entities go
#   unavailable.
PLOW_RETENTION_SECONDS = 15 * 60
# - A dynamic entity (camera / geo pin / plow tracker / plow camera) whose
#   id has been absent this long is removed from HA and the entity
#   registry, so Health does not accumulate unavailable entities forever.
ENTITY_REMOVAL_GRACE_SECONDS = 30 * 60

ATTRIBUTION = "Data from MnDOT Minnesota 511 (511mn.org)"
