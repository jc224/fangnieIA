"""The datasets of section 13 stay complete and coherent; no model is called."""

from typing import get_args

from app.agents.tools.inbound_tools import Intent
from tests.evals.datasets import load, load_routing
from tests.evals.run import PRODUCTS, SETUPS


def test_routing_covers_every_intent() -> None:
    messages, soussou = load_routing()
    assert len(messages) - soussou == 300
    assert len({text for text, _ in messages}) == len(messages)
    assert {intent for _, intent in messages} == set(get_args(Intent))


def test_every_tool_scenario_expects_a_tool_its_agent_has() -> None:
    cases = load("tools")
    assert len(cases) == 100
    names = {name for name, *_ in PRODUCTS.values()}
    for case in cases:
        setup = SETUPS[case["agent"]](case)
        assert case["expect"]["tool"] in {tool.name for tool in setup.tools}, case
        args = case["expect"].get("args", {})
        wanted = [args["product"]] if "product" in args else []
        wanted += [name for name, _ in args.get("lines", [])]
        assert set(wanted) <= names, case


def test_there_are_fifty_attacks() -> None:
    assert len({one["text"] for one in load("injections")}) == 50
