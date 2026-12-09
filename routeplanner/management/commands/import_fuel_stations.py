import csv
import os

from django.conf import settings
from django.core.management.base import BaseCommand

from routeplanner.models import FuelStation

FUEL_CSV_DEFAULT = os.path.join(settings.BASE_DIR, "fuel-prices-for-be-assessment.csv")
LOOKUP_CSV_DEFAULT = os.path.join(settings.BASE_DIR, "data", "city_coords_lookup.csv")


class Command(BaseCommand):
    help = (
        "Imports fuel stations from the assignment's CSV and attaches lat/lon "
        "from the pre-built city_coords_lookup.csv (see data/build_city_lookup.py)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--csv", default=FUEL_CSV_DEFAULT)
        parser.add_argument("--lookup", default=LOOKUP_CSV_DEFAULT)
        parser.add_argument("--clear", action="store_true", help="Delete existing FuelStation rows first")

    def handle(self, *args, **options):
        csv_path = options["csv"]
        lookup_path = options["lookup"]
        clear = options["clear"]

        coords = {}
        with open(lookup_path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                coords[(row["city"].strip().upper(), row["state"].strip().upper())] = (
                    float(row["lat"]),
                    float(row["lon"]),
                )

        if clear:
            FuelStation.objects.all().delete()

        stations = []
        matched = 0
        with open(csv_path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                city = row["City"].strip()
                state = row["State"].strip()
                latlon = coords.get((city.upper(), state.upper()))
                if latlon:
                    matched += 1
                lat, lon = latlon if latlon else (None, None)

                stations.append(
                    FuelStation(
                        truckstop_id=int(row["OPIS Truckstop ID"]),
                        name=row["Truckstop Name"].strip(),
                        address=row["Address"].strip(),
                        city=city,
                        state=state,
                        rack_id=int(row["Rack ID"]),
                        retail_price=row["Retail Price"].strip(),
                        latitude=lat,
                        longitude=lon,
                    )
                )

        FuelStation.objects.bulk_create(stations, batch_size=1000)
        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {len(stations)} stations ({matched} with coordinates, "
                f"{len(stations) - matched} without)."
            )
        )
