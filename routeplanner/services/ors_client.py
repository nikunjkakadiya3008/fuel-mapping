"""
Thin client for OpenRouteService (openrouteservice.org) — the free routing/
geocoding provider this project uses.

Runtime call budget per /api/route/ request: at most 2 geocode calls
(start + finish, skipped if the client already sends lat/lon) + 1 directions
call. That's the full set of external API calls this service makes per
request.
"""
import requests
from django.conf import settings

from .exceptions import GeocodingError, RoutingError

TIMEOUT_SECONDS = 15


def geocode(place_text):
    """Resolve a free-text place (address or city/state) to (lat, lon) within the US."""
    if not settings.ORS_API_KEY:
        raise GeocodingError("ORS_API_KEY is not configured on the server.")

    try:
        resp = requests.get(
            f"{settings.ORS_GEOCODE_BASE_URL}/search",
            params={
                "api_key": settings.ORS_API_KEY,
                "text": place_text,
                "boundary.country": "US",
                "size": 1,
            },
            timeout=TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        raise GeocodingError(f"Geocoding request failed for '{place_text}': {exc}") from exc

    features = data.get("features") or []
    if not features:
        raise GeocodingError(f"Could not geocode location: '{place_text}'")

    lon, lat = features[0]["geometry"]["coordinates"]
    label = features[0]["properties"].get("label", place_text)
    return {"lat": lat, "lon": lon, "label": label}


def get_route(start_lonlat, finish_lonlat):
    """
    Fetch a single driving route between two (lon, lat) points.

    Returns a dict with:
      - coordinates: list of (lon, lat) along the route geometry
      - distance_miles: total route distance
      - duration_seconds: total route duration
    """
    if not settings.ORS_API_KEY:
        raise RoutingError("ORS_API_KEY is not configured on the server.")

    try:
        resp = requests.post(
            f"{settings.ORS_DIRECTIONS_BASE_URL}/v2/directions/driving-car/geojson",
            headers={
                "Authorization": settings.ORS_API_KEY,
                "Content-Type": "application/json",
            },
            json={"coordinates": [list(start_lonlat), list(finish_lonlat)]},
            timeout=TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        detail = getattr(exc.response, "text", "") if hasattr(exc, "response") and exc.response else ""
        raise RoutingError(f"Routing request failed: {exc} {detail}") from exc

    try:
        feature = data["features"][0]
        coordinates = feature["geometry"]["coordinates"]
        summary = feature["properties"]["summary"]
    except (KeyError, IndexError) as exc:
        raise RoutingError(f"Unexpected routing response shape: {data}") from exc

    distance_meters = summary["distance"]
    duration_seconds = summary["duration"]

    return {
        "coordinates": coordinates,
        "distance_miles": distance_meters / 1609.344,
        "duration_seconds": duration_seconds,
    }
