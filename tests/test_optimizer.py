from copy import deepcopy

from rescue.benchmark import greedy, scenarios
from rescue.optimizer import solve


def test_integer_split_and_travel():
    day = scenarios()["initial"]
    plan = solve(day)
    assert plan["status"] == "OPTIMAL"
    assert (plan["assigned"], plan["unassigned"], plan["travel"]) == (80, 0, 47)
    deliveries = [s for r in plan["routes"] for s in r["stops"] if s["kind"] == "delivery"]
    assert {s["site"]: s["boxes"] for s in deliveries} == {"harbor": 20, "cedar": 40, "west": 20}
    for route in plan["routes"]:
        pickup, *drops = route["stops"]
        assert pickup["boxes"] == sum(stop["boxes"] for stop in drops)
        assert all(pickup["minute"] < stop["minute"] for stop in drops)


def test_two_vehicles_can_split_one_recipient():
    day = scenarios()["initial"]
    day["recipients"] = [{**day["recipients"][1], "capacity": 65}]
    day["drivers"][1]["end"] = 1120
    plan = solve(day)
    assert plan["assigned"] == 65
    assert all(r["stops"][-1]["site"] == "cedar" for r in plan["routes"])
    assert len(plan["routes"]) == 2


def test_infeasible_delivery_window():
    day = scenarios()["initial"]
    for recipient in day["recipients"]:
        recipient["closes"] = 1089
    assert solve(day)["unassigned"] == 80
    assert greedy(day)["unassigned"] == 80


def test_handling_is_a_hard_constraint():
    day = scenarios()["initial"]
    day["intake"]["offer"]["handling"] = "chilled"
    plan = solve(day)
    assert plan["assigned"] == 20
    assert plan["routes"][0]["driver"] == "eli"
    assert plan["routes"][0]["stops"][-1]["site"] == "west"


def test_baseline_obeys_same_constraints():
    for day in scenarios().values():
        initial = deepcopy(day)
        optimized, baseline = solve(day), greedy(day)
        assert optimized["assigned"] >= baseline["assigned"]
        if optimized["assigned"] == baseline["assigned"]:
            assert optimized["travel"] <= baseline["travel"]
        assert day == initial
