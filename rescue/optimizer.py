from itertools import permutations

from ortools.sat.python import cp_model

from .seed import MATRIX


def candidates(day, driver):
    """Build feasible ordered stop patterns. Waiting is allowed at every stop."""
    if driver["canceled"]:
        return []
    offer = day["intake"]["offer"]
    load = day["loads"].get(driver["id"])
    if offer["handling"] not in driver["handles"] or (load and not load["boxes"]):
        return []
    at = load["at"] if load else driver["at"]
    cap = load["boxes"] if load else driver["capacity"]
    time = max(day["now"], driver["start"])
    travel = 0
    pickup = None
    if load is None:
        travel = MATRIX[at]["bakery"]
        time = max(time + travel, offer["ready"])
        if time > offer["latest"] or time > driver["end"]:
            return []
        pickup = time
        at = "bakery"
    used = {}
    for stop in day["completed"]:
        if stop["kind"] == "delivery":
            used[stop["site"]] = used.get(stop["site"], 0) + stop["boxes"]
    recipients = [
        r for r in day["recipients"]
        if offer["handling"] in r["accepts"] and r["capacity"] > used.get(r["id"], 0)
    ]
    patterns = []
    for count in range(1, len(recipients) + 1):
        for order in permutations(recipients, count):
            clock, distance, previous = time, travel, at
            stops = []
            for recipient in order:
                site = recipient["id"]
                leg = MATRIX[previous][site]
                distance += leg
                clock = max(clock + leg, recipient["opens"])
                if clock > min(recipient["closes"], driver["end"]):
                    break
                stops.append({"site": site, "minute": clock,
                              "capacity": recipient["capacity"] - used.get(site, 0)})
                previous = site
            else:
                patterns.append({"stops": stops, "pickup": pickup, "from": load["at"] if load else driver["at"],
                                 "travel": distance, "capacity": cap})
    return patterns


def route(driver, pattern, quantities):
    stops = []
    if pattern["pickup"] is not None:
        stops.append({"kind": "pickup", "site": "bakery", "minute": pattern["pickup"], "boxes": sum(quantities)})
    for recipient, quantity in zip(pattern["stops"], quantities):
        stops.append({"kind": "delivery", "site": recipient["site"], "minute": recipient["minute"], "boxes": quantity})
    for index, stop in enumerate(stops):
        stop.update(driver=driver, id=f"{driver}-{index}")
    return {"driver": driver, "from": pattern["from"], "stops": stops, "travel": pattern["travel"]}


def balances(day):
    completed = sum(s["boxes"] for s in day["completed"] if s["kind"] == "delivery")
    offer = day["intake"]["offer"]
    at_donor = offer["quantity"] - completed - sum(load["boxes"] for load in day["loads"].values())
    return completed, at_donor


def summarize(day, routes, status):
    completed, at_donor = balances(day)
    planned = sum(s["boxes"] for r in routes for s in r["stops"] if s["kind"] == "delivery")
    scheduled_pickups = sum(s["boxes"] for r in routes for s in r["stops"] if s["kind"] == "pickup")
    missing = day["intake"]["offer"]["quantity"] - completed - planned
    reasons = []
    explained = 0
    for driver in day["drivers"]:
        load = day["loads"].get(driver["id"])
        if load and load["boxes"] and driver["canceled"]:
            explained += load["boxes"]
            reasons.append(f'{load["boxes"]} boxes remain with {driver["name"]} at '
                           f'{day["locations"][load["at"]]["name"]}. A coordinator must arrange a handoff.')
    latest = day["intake"]["offer"]["latest"]
    if at_donor > scheduled_pickups and day["now"] > latest:
        explained += at_donor - scheduled_pickups
        reasons.append(f'{at_donor - scheduled_pickups} boxes remain at Juniper Bakery. '
                       f'The {latest // 60:02}:{latest % 60:02} pickup deadline passed before replanning.')
    if missing > explained:
        reasons.append(f"No single binding constraint established for {missing - explained} boxes. "
                       "Review available vehicles, acceptance, capacity and windows.")
    return {"status": status, "routes": routes, "completed": day["completed"], "delivered": completed,
            "assigned": completed + planned, "unassigned": missing, "reasons": reasons,
            "travel": sum(r["travel"] for r in routes)}


def solve(day):
    model = cp_model.CpModel()
    _, available = balances(day)
    selections, donor_boxes, travel, all_boxes = [], [], [], []
    by_recipient = {}
    travel_bound = 0
    for driver in day["drivers"]:
        patterns = candidates(day, driver)
        travel_bound += max((p["travel"] for p in patterns), default=0)
        choices = []
        for index, pattern in enumerate(patterns):
            label = f'{driver["id"]}_{index}'
            selected = model.new_bool_var(label)
            choices.append(selected)
            travel.append(pattern["travel"] * selected)
            quantities = []
            for stop in pattern["stops"]:
                cap = stop["capacity"]
                boxes = model.new_int_var(0, cap, f'{label}_{stop["site"]}')
                model.add(boxes <= cap * selected)
                model.add(boxes >= selected)
                quantities.append(boxes)
                by_recipient.setdefault(stop["site"], (cap, []))[1].append(boxes)
            model.add(sum(quantities) <= pattern["capacity"] * selected)
            all_boxes.extend(quantities)
            if pattern["pickup"] is not None:
                donor_boxes.extend(quantities)
            selections.append((driver["id"], pattern, selected, quantities))
        if choices:
            model.add_at_most_one(choices)
    model.add(sum(donor_boxes) <= available)
    for cap, quantities in by_recipient.values():
        model.add(sum(quantities) <= cap)
    model.maximize((travel_bound + 1) * sum(all_boxes) - sum(travel))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5
    solver.parameters.num_search_workers = 1
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"Solver returned {solver.status_name(status)} without a usable plan")
    routes = [
        route(driver, pattern, [solver.value(q) for q in quantities])
        for driver, pattern, selected, quantities in selections if solver.value(selected)
    ]
    return summarize(day, routes, solver.status_name(status))
