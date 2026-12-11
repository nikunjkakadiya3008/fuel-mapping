# Fuel-Optimal Route Planner API

Given a start and finish location in the US, returns the driving route, the
cheapest set of fuel stops needed to cover it, and the total fuel cost.
Vehicle range (default 500 mi) and fuel economy (default 10 mpg) are
configurable - via `.env` for the server-wide default, or per-request by
passing `max_range_miles` / `mpg` in the request body.

## Stack

- Django 6.1 + Django REST Framework
- SQLite (bundled fuel price dataset, ~8k stations)
- [OpenRouteService](https://openrouteservice.org) - free routing + geocoding API (2,000 req/day free tier, no credit card)

## Why OpenRouteService

- One `/v2/directions` call returns the full route geometry, distance, and duration - no per-segment calls needed.
- A request only ever makes **2–3 external API calls**: geocode start, geocode finish, one directions call. That's the entire runtime call budget - well within the brief's "1 call ideal, 2–3 acceptable."
- Free tier, OSM-based data with strong US coverage, no credit card required to sign up.

## Fuel station geocoding - done once, offline, not at request time

The provided `fuel-prices-for-be-assessment.csv` has no coordinates, and its
"Address" column is highway-exit text (e.g. `I-44, EXIT 283 & US-69`), not a
geocodable street address. Rather than burn thousands of geocoding API calls
per station, station coordinates are resolved **once, offline**, by joining
each station's City/State against the free, public-domain **US Census
Gazetteer** (Places + County Subdivisions files) - no API key, no rate
limit. That covers ~95% of US rows. The remaining long tail (mostly tiny
unincorporated communities, plus a few Canadian cities in the source data
that are outside the US anyway) is filled in with a single rate-limited pass
over Nominatim (1 req/sec, per its usage policy). The result is committed as
`data/city_coords_lookup.csv` (~3,900 rows) so cloning the repo doesn't
require re-running any of this.

This means the only geocoding calls made **per API request** are for the
user-supplied start/finish text - station coordinates are already cached
in the database.

Regenerate it if needed: `python data/build_city_lookup.py` (takes ~7 min due to the Nominatim rate limit).

## Fuel stop algorithm

1. Fetch the route geometry once from ORS.
2. Build (or reuse a cached) KD-tree over all ~8,151 stations, and walk the
   route polyline (resampled to ~1-mile spacing) to find every station
   within `FUEL_STATION_CORRIDOR_MILES` (default 5mi) of the route, each
   tagged with its distance along the route. This is pure in-memory/DB
   computation - no external API calls.
3. Plan stops with a shortest-path DP: treat the start, every corridor
   candidate, and the destination as nodes ordered by distance along the
   route. An edge j -> i is only valid if that gap is within the tank's
   range (`max_range_miles`, default 500mi, already paid for before the
   trip), and costs `(leg miles / mpg) * price at j`. The cheapest path
   from start to destination gives the true cost-minimizing set of stops -
   not just the cheapest station reachable at each step, since a pricier
   station near the destination can beat a cheaper one far from it.
4. Cost = Σ over each leg `(leg miles / mpg) * price at the stop that leg's fuel was bought at`.

See `routeplanner/services/fuel_optimizer.py` for the exact logic and
reasoning.

## Setup

```bash
python -m venv venv
./venv/Scripts/activate      # Windows
pip install -r requirements.txt

cp .env.example .env
# edit .env, set ORS_API_KEY (free key: https://openrouteservice.org/dev/#/signup)

python manage.py migrate
python manage.py import_fuel_stations   # loads the ~8,151 stations + cached coordinates
python manage.py runserver
```

## API

### `POST /api/route/`

Request:
```json
{"start": "Los Angeles, CA", "finish": "New York, NY"}
```

`max_range_miles` and `mpg` are optional - omit them to use the server's
`.env` defaults (500 mi / 10 mpg), or pass them to override per request:
```json
{"start": "Los Angeles, CA", "finish": "New York, NY", "max_range_miles": 400, "mpg": 12}
```

Response:
```json
{
  "start": {"input": "Los Angeles, CA", "resolved": "Los Angeles, CA, USA", "lat": 34.05, "lon": -118.24},
  "finish": {"input": "New York, NY", "resolved": "New York, NY, USA", "lat": 40.71, "lon": -74.00},
  "distance_miles": 2789.3,
  "duration_hours": 41.2,
  "vehicle": {"max_range_miles": 500, "mpg": 10},
  "fuel_stops": [
    {
      "sequence": 1,
      "name": "PILOT TRAVEL CENTER #1243",
      "address": "I-8, EXIT 119 & SR-85",
      "city": "Gila Bend",
      "state": "AZ",
      "price_per_gallon": 3.899,
      "latitude": 32.95,
      "longitude": -112.72,
      "distance_from_start_miles": 480.2
    }
  ],
  "total_gallons": 278.93,
  "total_fuel_cost_usd": 912.47,
  "route_geometry": {"type": "LineString", "coordinates": [[-118.24, 34.05], ...]}
}
```

`route_geometry` is a standard GeoJSON LineString - drop it straight into
Leaflet/Mapbox GL/any map library to render the route and stop markers.
Note `fuel_stops` is returned before `route_geometry` in the response.

Error responses: `400` (bad input / can't geocode), `502` (routing provider
failed), `422` (no combination of known stations can cover the route — a
real gap in station coverage along that corridor).

## Tests

```bash
python manage.py test
```


# Run Command
.\venv\Scripts\python.exe manage.py runserver
