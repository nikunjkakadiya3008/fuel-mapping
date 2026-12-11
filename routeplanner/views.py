from django.conf import settings
from django.views.generic import TemplateView
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RouteRequestSerializer
from .services import ors_client
from .services.exceptions import GeocodingError, RouteInfeasibleError, RoutingError
from .services.fuel_optimizer import plan_fuel_stops
from .services.geometry import cumulative_distances_miles, resample_route
from .services.station_index import find_corridor_stations


class MapView(TemplateView):
    """Minimal Leaflet-based frontend for visualizing /api/route/ results."""

    template_name = "map.html"


class RoutePlanView(APIView):
    """
    POST /api/route/
    Body: {"start": "Los Angeles, CA", "finish": "New York, NY"}

    Makes at most 3 external API calls total (geocode start, geocode
    finish, one directions call) and returns the route geometry, the
    recommended fuel stops along it, and the total estimated fuel cost.
    """

    def post(self, request):
        req = RouteRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        start_text = req.validated_data["start"]
        finish_text = req.validated_data["finish"]
        max_range_miles = req.validated_data.get("max_range_miles", settings.VEHICLE_MAX_RANGE_MILES)
        mpg = req.validated_data.get("mpg", settings.VEHICLE_MPG)

        try:
            start = ors_client.geocode(start_text)
            finish = ors_client.geocode(finish_text)
        except GeocodingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        try:
            route = ors_client.get_route((start["lon"], start["lat"]), (finish["lon"], finish["lat"]))
        except RoutingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

        coordinates = route["coordinates"]
        cumulative = cumulative_distances_miles(coordinates)
        resampled = resample_route(coordinates, cumulative, step_miles=1.0)

        candidates = find_corridor_stations(resampled, settings.FUEL_STATION_CORRIDOR_MILES)

        try:
            plan = plan_fuel_stops(
                candidates,
                total_distance_miles=route["distance_miles"],
                max_range_miles=max_range_miles,
                mpg=mpg,
            )
        except RouteInfeasibleError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        fuel_stops = [
            {
                "sequence": i + 1,
                "name": stop["name"],
                "address": stop["address"],
                "city": stop["city"],
                "state": stop["state"],
                "price_per_gallon": float(stop["retail_price"]),
                "latitude": stop["latitude"],
                "longitude": stop["longitude"],
                "distance_from_start_miles": round(stop["distance_along_route_miles"], 1),
            }
            for i, stop in enumerate(plan["stops"])
        ]

        return Response(
            {
                "start": {"input": start_text, "resolved": start["label"], "lat": start["lat"], "lon": start["lon"]},
                "finish": {"input": finish_text, "resolved": finish["label"], "lat": finish["lat"], "lon": finish["lon"]},
                "distance_miles": round(route["distance_miles"], 1),
                "duration_hours": round(route["duration_seconds"] / 3600, 2),
                "vehicle": {
                    "max_range_miles": max_range_miles,
                    "mpg": mpg,
                },
                "fuel_stops": fuel_stops,
                "total_gallons": plan["total_gallons"],
                "total_fuel_cost_usd": plan["total_fuel_cost"],
                "route_geometry": {"type": "LineString", "coordinates": coordinates},
            }
        )
