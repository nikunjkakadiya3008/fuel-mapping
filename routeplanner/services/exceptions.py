class RoutePlannerError(Exception):
    """Base error for the route planning pipeline."""


class GeocodingError(RoutePlannerError):
    """Raised when a start/finish location can't be resolved to coordinates."""


class RoutingError(RoutePlannerError):
    """Raised when the routing provider fails to return a route."""


class RouteInfeasibleError(RoutePlannerError):
    """Raised when no combination of known fuel stations can cover the route."""
