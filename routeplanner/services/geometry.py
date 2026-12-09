"""Small geometry helpers for working with route polylines in miles."""
import math

EARTH_RADIUS_MILES = 3958.8


def haversine_miles(lon1, lat1, lon2, lat2):
    lat1_r, lat2_r = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1, math.sqrt(a)))


def cumulative_distances_miles(coordinates):
    """coordinates: list of (lon, lat). Returns a same-length list of cumulative miles."""
    cum = [0.0]
    for (lon1, lat1), (lon2, lat2) in zip(coordinates, coordinates[1:]):
        cum.append(cum[-1] + haversine_miles(lon1, lat1, lon2, lat2))
    return cum


def resample_route(coordinates, cumulative_miles, step_miles=1.0):
    """
    Thin out a dense route polyline to ~step_miles spacing to keep corridor
    search cheap, while always keeping the first and last point.

    Returns a list of (lon, lat, distance_along_route_miles).
    """
    if not coordinates:
        return []

    points = [(coordinates[0][0], coordinates[0][1], 0.0)]
    next_threshold = step_miles
    for (lon, lat), dist in zip(coordinates[1:], cumulative_miles[1:]):
        if dist >= next_threshold:
            points.append((lon, lat, dist))
            next_threshold += step_miles

    last = coordinates[-1]
    if points[-1][:2] != (last[0], last[1]):
        points.append((last[0], last[1], cumulative_miles[-1]))
    return points
