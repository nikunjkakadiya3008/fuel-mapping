"""
Chooses which fuel stations to stop at along a route, minimizing total
fuel spend.

Assumptions (from the assignment brief):
  - The vehicle starts with a full tank, good for `max_range_miles`
    (default 500 mi), already paid for before the trip starts — so it is
    not counted in the returned fuel cost.
  - Every chosen stop tops the tank back up to full (realistic: drivers
    don't make two stops 20 miles apart to buy half a tank each).
  - Fuel economy is a flat `mpg` (default 10).

Picking the cheapest *price* station within reach at each step is NOT the
same as picking the cheapest *total cost* option: a pricier station close
to the destination can beat a cheaper one far from it, because you end up
buying far fewer gallons there. So this uses a shortest-path DP instead of
a local greedy: treat the start, every corridor candidate, and the
destination as nodes ordered by distance along the route; the cost of an
edge j -> i (only valid if the gap is within the tank's range) is the fuel
bought at j's price to cover that leg. The cheapest path from start to
destination gives the true cost-minimizing set of stops.
"""
from .exceptions import RouteInfeasibleError


def plan_fuel_stops(candidates, total_distance_miles, max_range_miles, mpg):
    """
    candidates: list of dicts with at least `distance_along_route_miles` and
    `retail_price`.

    Returns {"stops": [...], "total_fuel_cost": float, "total_gallons": float}
    """
    nodes = (
        [{"distance_along_route_miles": 0.0, "retail_price": 0.0, "_role": "start"}]
        + sorted(candidates, key=lambda c: c["distance_along_route_miles"])
        + [{"distance_along_route_miles": total_distance_miles, "_role": "end"}]
    )
    n = len(nodes)

    INF = float("inf")
    best_cost = [INF] * n
    best_cost[0] = 0.0
    parent = [None] * n

    for i in range(1, n):
        pos_i = nodes[i]["distance_along_route_miles"]
        for j in range(i):
            if nodes[j].get("_role") == "end":
                continue
            if best_cost[j] == INF:
                continue
            leg_miles = pos_i - nodes[j]["distance_along_route_miles"]
            if leg_miles > max_range_miles:
                continue
            cost = best_cost[j] + (leg_miles / mpg) * float(nodes[j]["retail_price"])
            if cost < best_cost[i]:
                best_cost[i] = cost
                parent[i] = j

    if best_cost[n - 1] == INF:
        raise RouteInfeasibleError(
            f"No combination of known fuel stations within {max_range_miles}-mile hops "
            "covers this route — there's a gap too large along the corridor."
        )

    stops = []
    cur = parent[n - 1]
    while cur is not None and cur != 0:
        stops.append(nodes[cur])
        cur = parent[cur]
    stops.reverse()

    return {
        "stops": stops,
        "total_fuel_cost": round(best_cost[n - 1], 2),
        "total_gallons": round(total_distance_miles / mpg, 3),
    }
