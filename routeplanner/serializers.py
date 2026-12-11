from rest_framework import serializers


class RouteRequestSerializer(serializers.Serializer):
    start = serializers.CharField(max_length=255, help_text="Start location, e.g. 'Los Angeles, CA'")
    finish = serializers.CharField(max_length=255, help_text="Finish location, e.g. 'New York, NY'")
    max_range_miles = serializers.FloatField(
        required=False, min_value=1, help_text="Tank range in miles. Defaults to VEHICLE_MAX_RANGE_MILES."
    )
    mpg = serializers.FloatField(
        required=False, min_value=1, help_text="Vehicle fuel economy in miles per gallon. Defaults to VEHICLE_MPG."
    )
