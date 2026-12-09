from rest_framework import serializers


class RouteRequestSerializer(serializers.Serializer):
    start = serializers.CharField(max_length=255, help_text="Start location, e.g. 'Los Angeles, CA'")
    finish = serializers.CharField(max_length=255, help_text="Finish location, e.g. 'New York, NY'")
