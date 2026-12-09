"""
One-time offline script (NOT called at API runtime).

Builds data/city_coords_lookup.csv by joining the fuel-prices CSV's
City/State values against the free US Census Gazetteer files (Places +
County Subdivisions), with a Nominatim fallback (rate-limited to 1 req/sec,
politeness policy) for the small remainder that the Census files don't cover.

Run once during project setup:
    python data/build_city_lookup.py
"""
import csv
import re
import time
import urllib.parse
import urllib.request
import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FUEL_CSV = os.path.join(BASE_DIR, "..", "fuel-prices-for-be-assessment.csv")
PLACES_TXT = os.path.join(BASE_DIR, "2023_Gaz_place_national.txt")
COUSUB_TXT = os.path.join(BASE_DIR, "2023_Gaz_cousubs_national.txt")
OUT_CSV = os.path.join(BASE_DIR, "city_coords_lookup.csv")

US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID",
    "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS",
    "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK",
    "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV",
    "WI", "WY", "DC",
}

SUFFIX_RE = re.compile(
    r"\s+(city|town|village|borough|CDP|municipality|charter township|township|CCD)$",
    re.IGNORECASE,
)


def load_gaz(path, name_idx, usps_idx, lat_idx, lon_idx):
    g = {}
    with open(path, encoding="utf-8") as f:
        f.readline()
        for line in f:
            parts = line.rstrip("\n").split("\t")
            usps = parts[usps_idx].strip().upper()
            name = parts[name_idx].strip()
            clean = SUFFIX_RE.sub("", name).strip().upper()
            g.setdefault((clean, usps), (parts[lat_idx].strip(), parts[lon_idx].strip()))
    return g


def nominatim_geocode(city, state):
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"city": city, "state": state, "country": "USA", "format": "json", "limit": 1}
    )
    req = urllib.request.Request(url, headers={"User-Agent": "fuel-route-assessment/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
            if data:
                return data[0]["lat"], data[0]["lon"]
    except Exception as exc:
        print(f"  Nominatim failed for {city}, {state}: {exc}")
    return None


def main():
    places = load_gaz(PLACES_TXT, 3, 0, 10, 11)
    cousubs = load_gaz(COUSUB_TXT, 3, 0, 9, 10)

    fuel_keys = set()
    with open(FUEL_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            city = row["City"].strip().upper()
            state = row["State"].strip().upper()
            if state in US_STATES:
                fuel_keys.add((city, state))

    results = {}
    unmatched = []
    for key in fuel_keys:
        hit = places.get(key) or cousubs.get(key)
        if hit:
            results[key] = hit
        else:
            unmatched.append(key)

    print(f"Census match: {len(results)}/{len(fuel_keys)}; falling back for {len(unmatched)} via Nominatim")

    for i, (city, state) in enumerate(unmatched, 1):
        coords = nominatim_geocode(city, state)
        if coords:
            results[(city, state)] = coords
            print(f"  [{i}/{len(unmatched)}] {city}, {state} -> {coords}")
        else:
            print(f"  [{i}/{len(unmatched)}] {city}, {state} -> NOT FOUND")
        time.sleep(1.1)  # Nominatim usage policy: max 1 req/sec

    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["city", "state", "lat", "lon"])
        for (city, state), (lat, lon) in sorted(results.items()):
            w.writerow([city, state, lat, lon])

    print(f"Wrote {len(results)} city/state coordinates to {OUT_CSV}")


if __name__ == "__main__":
    main()
