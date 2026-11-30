"""Compare with a nearest-feasible-stop greedy policy on seeded simulations."""
from copy import deepcopy
import json

from .optimizer import balances, candidates, route, solve, summarize
from .seed import MATRIX, new_day


def demo_offer():
    return {"donor": "Juniper Bakery", "food": "assorted pastries", "quantity": 80,
            "handling": "ambient", "ready": 1080, "latest": 1090}


def greedy(day):
    _, available = balances(day)
    remaining = {r["id"]: r["capacity"] for r in day["recipients"]}
    for stop in day["completed"]:
        if stop["kind"] == "delivery":
            remaining[stop["site"]] -= stop["boxes"]
    routes = []
    for driver in day["drivers"]:
        patterns = candidates(day, driver)
        if not patterns:
            continue
        onboard = driver["id"] in day["loads"]
        budget = patterns[0]["capacity"] if onboard else min(available, patterns[0]["capacity"])
        path, quantities = [], []
        previous = patterns[0]["from"] if onboard else "bakery"
        while budget:
            options = [p for p in patterns if len(p["stops"]) == len(path) + 1
                       and [s["site"] for s in p["stops"][:-1]] == path
                       and remaining[p["stops"][-1]["site"]]]
            if not options:
                break
            chosen = min(options, key=lambda p: (MATRIX[previous][p["stops"][-1]["site"]],
                                                 p["stops"][-1]["site"]))
            site = chosen["stops"][-1]["site"]
            amount = min(remaining[site], budget)
            remaining[site] -= amount
            budget -= amount
            if not onboard:
                available -= amount
            path.append(site)
            previous = site
            quantities.append(amount)
        if path:
            chosen = next(p for p in patterns if [s["site"] for s in p["stops"]] == path)
            routes.append(route(driver["id"], chosen, quantities))
    return summarize(day, routes, "GREEDY")


def scenarios():
    initial = new_day()
    initial["intake"] = {"offer": demo_offer()}
    tight = deepcopy(initial)
    tight["recipients"][1]["closes"] = 1104
    revised = deepcopy(initial)
    initial_plan = solve(initial)
    maya = next(r for r in initial_plan["routes"] if r["driver"] == "maya")
    pickup, delivered = maya["stops"][:2]
    revised.update(now=delivered["minute"], completed=[pickup, delivered],
                   loads={"maya": {"boxes": pickup["boxes"] - delivered["boxes"], "at": delivered["site"]}})
    revised["drivers"][1]["canceled"] = True
    return {"initial": initial, "tight kitchen window": tight, "cancellation": revised}


if __name__ == "__main__":
    for scenario, day in scenarios().items():
        for method in (greedy, solve):
            plan = method(day)
            print(json.dumps({"simulation": scenario, "method": method.__name__,
                              "scheduled_boxes_within_windows": plan["assigned"] - plan["delivered"],
                              "already_delivered_boxes": plan["delivered"],
                              "planned_travel_minutes": plan["travel"], "status": plan["status"]}))
