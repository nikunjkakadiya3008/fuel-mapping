"""
In-memory spatial index over FuelStation rows, so corridor lookups never hit
the database or an external API per request — it's built once per process
and reused for every /api/route/ call.
"""
import math
import threading

import numpy as np
from scipy.spatial import cKDTree

from .geometry import haversine_miles

_lock = threading.Lock()
_cache = None  # {"tree": cKDTree, "stations": [...], "ref_cos_lat": float}

# A single reference latitude for the whole continental US, used to convert
# degrees of longitude to approximate miles when building the flat KD-tree.
# This is a deliberate simplification (~15% east-west error at the extreme
# latitudes) that's acceptable for a corridor *pre-filter*; see README.
_REFERENCE_LAT_DEG = 39.0
_MILES_PER_DEG_LAT = 69.0


def _build_index():
    from ..models import FuelStation

    stations = list(
        FuelStation.objects.filter(latitude__isnull=False, longitude__isnull=False).values(
            "id", "name", "address", "city", "state", "retail_price", "latitude", "longitude"
        )
    )
    cos_ref = math.cos(math.radians(_REFERENCE_LAT_DEG))
    miles_per_deg_lon = _MILES_PER_DEG_LAT * cos_ref

    coords = np.array(
        [(s["longitude"] * miles_per_deg_lon, s["latitude"] * _MILES_PER_DEG_LAT) for s in stations]
    )
    tree = cKDTree(coords) if len(coords) else None
    return {"tree": tree, "stations": stations, "miles_per_deg_lon": miles_per_deg_lon}


def get_index(force_refresh=False):
    global _cache
    if _cache is None or force_refresh:
        with _lock:
            if _cache is None or force_refresh:
                _cache = _build_index()
    return _cache


def find_corridor_stations(route_points, corridor_miles):
    """
    route_points: list of (lon, lat, distance_along_route_miles), already
    resampled to ~1 mile spacing.

    Returns a list of dicts, one per unique station found within
    corridor_miles of any sampled route point, each annotated with its
    estimated distance_along_route_miles (the minimum over all route points
    that matched it).
    """
    index = get_index()
    tree, stations = index["tree"], index["stations"]
    if tree is None or not route_points:
        return []

    miles_per_deg_lon = index["miles_per_deg_lon"]
    best_by_station = {}

    for lon, lat, dist_along in route_points:
        query_point = (lon * miles_per_deg_lon, lat * _MILES_PER_DEG_LAT)
        nearby_idx = tree.query_ball_point(query_point, r=corridor_miles)
        for idx in nearby_idx:
            station = stations[idx]
            actual_offset = haversine_miles(lon, lat, station["longitude"], station["latitude"])
            if actual_offset > corridor_miles:
                continue
            sid = station["id"]
            if sid not in best_by_station or dist_along < best_by_station[sid]["distance_along_route_miles"]:
                best_by_station[sid] = {**station, "distance_along_route_miles": dist_along}

    return sorted(best_by_station.values(), key=lambda s: s["distance_along_route_miles"])
