import pytest

from rescue.evaluate import CASES
from rescue.intake import Fact, update_intake, validate
from rescue.seed import MESSAGE, REPLY


@pytest.mark.parametrize("name,message,expected,clarify", CASES, ids=[c[0] for c in CASES])
def test_fixture_corpus(name, message, expected, clarify):
    state = update_intake(None, message, "demo")
    assert {k: state["facts"].get(k, {}).get("value") for k in expected} == expected
    assert bool(state["question"]) == clarify
    assert state["offer"] is None


def test_follow_up_and_evidence():
    state = update_intake(update_intake(None, MESSAGE, "demo"), REPLY, "demo")
    assert len(state["messages"]) == 2
    assert state["facts"]["latest"] == {"value": 1090, "excerpt": "Latest pickup is 6:10 PM"}
    assert not state["question"]
    assert validate("latest", Fact(value="6:10 PM", excerpt=REPLY), REPLY) == 1090
    assert validate("latest", Fact(value="6 PM", excerpt="ready by 6"), MESSAGE) is None
    assert validate("quantity", Fact(value="99", excerpt="99 boxes"), MESSAGE) is None
