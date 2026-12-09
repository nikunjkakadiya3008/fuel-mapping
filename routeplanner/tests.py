from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from routeplanner.models import FuelStation
from routeplanner.services.exceptions import RouteInfeasibleError
from routeplanner.services.fuel_optimizer import plan_fuel_stops
from routeplanner.services.geometry import cumulative_distances_miles, haversine_miles, resample_route


class GeometryTests(TestCase):
    def test_haversine_known_distance(self):
        # LA to NYC is ~2,450 miles as the crow flies.
        la = (-118.2437, 34.0522)
        nyc = (-74.0060, 40.7128)
        dist = haversine_miles(la[0], la[1], nyc[0], nyc[1])
        self.assertAlmostEqual(dist, 2450, delta=50)

    def test_cumulative_and_resample(self):
        coords = [(0, 0), (0, 1), (0, 2)]
        cum = cumulative_distances_miles(coords)
        self.assertEqual(len(cum), 3)
        self.assertEqual(cum[0], 0)
        self.assertGreater(cum[-1], cum[1] > 0 and cum[1])

        resampled = resample_route(coords, cum, step_miles=cum[-1] / 2)
        self.assertEqual(resampled[0][:2], coords[0])
        self.assertEqual(resampled[-1][:2], coords[-1])


class FuelOptimizerTests(TestCase):
    def test_no_stop_needed_within_range(self):
        plan = plan_fuel_stops([], total_distance_miles=400, max_range_miles=500, mpg=10)
        self.assertEqual(plan["stops"], [])
        self.assertEqual(plan["total_fuel_cost"], 0)

    def test_picks_lowest_total_cost_not_lowest_price(self):
        candidates = [
            {"distance_along_route_miles": 100, "retail_price": 4.00, "name": "Expensive"},
            {"distance_along_route_miles": 300, "retail_price": 3.00, "name": "Cheap"},
            {"distance_along_route_miles": 480, "retail_price": 3.50, "name": "Mid"},
        ]
        # 700mi trip, one stop needed. Stopping at "Cheap" means buying 400mi
        # worth of fuel at $3.00 = $120. Stopping at "Mid" (pricier per
        # gallon) only requires buying the last 220mi at $3.50 = $77, since
        # the first 480mi are covered by the free starting tank. The
        # cheapest-total option is Mid, even though its price per gallon is
        # higher than Cheap's — this is exactly why a price-only greedy is
        # wrong and the optimizer must account for gallons needed too.
        plan = plan_fuel_stops(candidates, total_distance_miles=700, max_range_miles=500, mpg=10)
        self.assertEqual([s["name"] for s in plan["stops"]], ["Mid"])
        self.assertEqual(plan["total_fuel_cost"], 77.0)

    def test_skips_early_stop_when_a_single_later_stop_is_cheaper_overall(self):
        # A (mile 100, pricier) is reachable from the start, and B (mile
        # 490, cheaper) is reachable directly from the start too (490 <=
        # 500) without ever stopping at A. Routing through A first would
        # cost more than skipping straight to B, so A should not appear in
        # the plan.
        candidates = [
            {"distance_along_route_miles": 100, "retail_price": 3.00, "name": "A"},
            {"distance_along_route_miles": 490, "retail_price": 2.50, "name": "B"},
        ]
        plan = plan_fuel_stops(candidates, total_distance_miles=600, max_range_miles=500, mpg=10)
        self.assertEqual([s["name"] for s in plan["stops"]], ["B"])
        # leg B(490) -> destination(600) = 110mi / 10mpg * $2.50 = $27.50
        self.assertEqual(plan["total_fuel_cost"], 27.5)

    def test_infeasible_gap_raises(self):
        candidates = [{"distance_along_route_miles": 50, "retail_price": 3.00, "name": "Near"}]
        with self.assertRaises(RouteInfeasibleError):
            plan_fuel_stops(candidates, total_distance_miles=1200, max_range_miles=500, mpg=10)


class RoutePlanViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        FuelStation.objects.create(
            truckstop_id=1, name="Cheap Gas", address="Main St", city="Midtown", state="KS",
            rack_id=1, retail_price="3.00", latitude=38.0, longitude=-98.0,
        )
        FuelStation.objects.create(
            truckstop_id=2, name="Pricey Gas", address="Side St", city="Midtown", state="KS",
            rack_id=1, retail_price="4.50", latitude=38.01, longitude=-98.01,
        )

    @patch("routeplanner.views.ors_client.get_route")
    @patch("routeplanner.views.ors_client.geocode")
    def test_route_endpoint_returns_fuel_plan(self, mock_geocode, mock_get_route):
        mock_geocode.side_effect = [
            {"lat": 39.0, "lon": -100.0, "label": "Start"},
            {"lat": 37.0, "lon": -96.0, "label": "Finish"},
        ]
        # A straight line roughly through the fuel stations above, ~600 miles.
        mock_get_route.return_value = {
            "coordinates": [[-100.0, 39.0], [-98.0, 38.0], [-96.0, 37.0]],
            "distance_miles": 600.0,
            "duration_seconds": 36000,
        }

        resp = self.client.post("/api/route/", {"start": "A", "finish": "B"}, format="json")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["distance_miles"], 600.0)
        self.assertTrue(len(data["fuel_stops"]) >= 1)
        self.assertEqual(data["fuel_stops"][0]["name"], "Cheap Gas")
        self.assertIn("route_geometry", data)
        self.assertGreater(data["total_fuel_cost_usd"], 0)
