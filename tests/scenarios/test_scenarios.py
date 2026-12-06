"""Scenarios: whole adventures played through the engine on real content.

Design: this is the only test that reads content/ to play it; unit tests
build small states in code (M2 plan).
"""

from pathlib import Path

import pytest

from tabletop_gm.core.entity import DEFEATED, WIELDING
from tests.scenarios.runner import load_scenario, play

HERE = Path(__file__).parent
V5 = HERE / "v5_adventure.yaml"


@pytest.fixture(scope="module")
def v5():
    scenario = load_scenario(V5)
    return scenario, play(scenario)


def test_only_the_expected_refusals_happen(v5):
    scenario, played = v5
    expected = [
        (i, s.expect_refusal)
        for i, s in enumerate(scenario.steps)
        if s.expect_refusal
    ]

    assert played.refusals == expected


def test_moving_east_before_opening_the_gate_is_blocked(v5):
    _, played = v5
    [blocked] = [r for r in played.results if r.refusal is not None]

    assert blocked.refusal.reason == "exit_blocked"
    assert blocked.refusal.details["blocked_by"] == "feat.gate"
    assert blocked.events == []


def test_the_adventure_ends_as_expected(v5):
    scenario, played = v5
    state, expect = played.state, scenario.expect

    for entity_id in expect["defeated"]:
        assert state.get(entity_id).has_tag(DEFEATED)
    for holder, items in expect["holds"].items():
        assert set(items) <= set(state.get(holder).inventory)
    for wielder, item in expect["wielding"].items():
        assert state.get(wielder).relations[WIELDING] == item
    for entity_id, coins in expect["coins"].items():
        assert state.get(entity_id).number("coins") == coins
    for entity_id, attributes in expect["attributes"].items():
        for name, value in attributes.items():
            assert state.get(entity_id).attributes[name] == value
    for entity_id, location in expect["location"].items():
        assert state.location_of(entity_id) == location
    assert state.turn_order is not None
    assert state.turn_order.mode == expect["mode"]


def test_the_goblin_took_its_turn(v5):
    _, played = v5
    goblin_resolutions = [
        o
        for r in played.results
        for o in r.resolutions
        if o.actor == "npc.goblin"
    ]

    assert goblin_resolutions, "the goblin never acted"


def test_the_same_seed_plays_the_same_game():
    scenario = load_scenario(V5)

    first, second = play(scenario), play(scenario)

    assert first.state == second.state
    assert [r.events for r in first.results] == [
        r.events for r in second.results
    ]


def test_event_ids_are_unique_and_increase_across_the_game(v5):
    _, played = v5
    numbers = [
        int(event.id.removeprefix("e"))
        for result in played.results
        for event in result.events
    ]

    assert numbers == list(range(1, len(numbers) + 1))
