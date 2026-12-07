"""Scenarios: whole adventures played through the engine on real content.

Design: this is the only test that reads content/ to play it; unit tests
build small states in code (M2 plan).
"""

from itertools import pairwise
from pathlib import Path

import pytest

from tabletop_gm.core.entity import DEFEATED, WIELDING
from tabletop_gm.core.space.distance import feet_between
from tabletop_gm.core.space.grid import Grid
from tabletop_gm.engine import COMMAND_REFUSED
from tabletop_gm.modules.knowledge.effects import REVEALED
from tabletop_gm.procedures.participation import would_start_combat
from tabletop_gm.procedures.triggers import REACTION_QUEUED
from tabletop_gm.procedures.turns import COMBAT_START, REACTION_DROPPED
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
    [blocked] = [
        r
        for r in played.results
        if r.refusal is not None and r.refusal.reason == "exit_blocked"
    ]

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


CAVE_WALK = 9
"""The step that walks toward the goblin in the cave, out of combat."""


def test_the_cave_walk_bends_round_the_pillar_and_stops_when_seen(v5):
    scenario, played = v5
    assert scenario.steps[CAVE_WALK].args == {"toward": "npc.goblin"}
    walk = played.steps[CAVE_WALK]
    [move] = [e for e in walk.events if e.type == "effect.move"]
    squares = [tuple(move.data["start"])]
    squares += [tuple(square) for square in move.data["path"]]
    steps = {(b[0] - a[0], b[1] - a[1]) for a, b in pairwise(squares)}
    state, engine = walk.state, played.engine
    grid = Grid.build(state, "loc.cave")
    goblin = state.get("npc.goblin").position

    # It bends: more than one direction, never through the pillar.
    assert len(steps) > 1
    assert not set(squares) & grid.movement_blocked
    # It stops on the first square where the goblin would join.
    assert move.data["stopped_short"] is True
    assert would_start_combat(
        state, engine.ruleset, grid, "pc.traveler", squares[-1]
    )
    assert not any(
        would_start_combat(state, engine.ruleset, grid, "pc.traveler", sq)
        for sq in squares[:-1]
    )
    assert feet_between(squares[-1], goblin) <= engine.ruleset.join_distance
    # Combat starts there.
    assert COMBAT_START in [e.type for e in walk.events]
    assert walk.turn.mode == "combat"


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


REVEALS = [
    # The world's load: what each character sees where it starts.
    ("loc.square.look", "npc.odo"),
    ("item.sword.look", "npc.odo"),
    ("loc.square.look", "pc.traveler"),
    ("npc.odo.look", "pc.traveler"),
    ("npc.odo.stall", "pc.traveler"),
    ("item.sword.look", "pc.traveler"),
    ("loc.cave.look", "npc.goblin"),
    ("feat.pillar_1.look", "npc.goblin"),
    # Odo tells the price, after the refused buy and before the next one.
    ("item.sword.price", "pc.traveler"),
    # The road, then the cave, then the goblin once it is in view.
    ("loc.gate_road.look", "pc.traveler"),
    ("loc.gate_road.tracks", "pc.traveler"),
    ("feat.gate.look", "pc.traveler"),
    ("loc.cave.look", "pc.traveler"),
    ("feat.pillar_1.look", "pc.traveler"),
    ("npc.goblin.look", "pc.traveler"),
    ("item.sword.look", "npc.goblin"),
]


def test_each_reveal_is_an_event_in_order(v5):
    _, played = v5
    events = [e for r in played.results for e in r.events]

    reveals = [
        (e.data["ref"], e.data["to"]) for e in events if e.type == REVEALED
    ]

    assert reveals == REVEALS


def test_odo_tells_the_price_between_the_refused_and_the_good_buy(v5):
    _, played = v5
    refused, bought = [r for r in played.steps if _is_buy(r)]
    told = next(
        r
        for r in played.results
        if any(
            e.type == REVEALED and e.data["ref"] == "item.sword.price"
            for e in r.events
        )
    )
    order = played.results.index

    assert refused.refusal is not None
    assert refused.refusal.reason == "price_unknown"
    assert bought.refusal is None
    assert order(refused) < order(told) < order(bought)
    assert told.decided_by == "gm_agent"


def _is_buy(result) -> bool:
    if result.refusal is not None:
        return result.refusal.reason == "price_unknown"
    return any(
        e.type == "command" and e.data["command"] == "buy"
        for e in result.events
    )


def test_the_refused_buy_is_one_event_naming_odo_then_his_reaction(v5):
    _, played = v5
    [refused] = [r for r in played.steps if r.refusal and _is_buy(r)]

    [record, queued] = refused.events

    assert record.type == COMMAND_REFUSED
    assert record.data["addressee"] == "npc.odo"
    assert record.data["reason"] == "price_unknown"
    assert queued.type == REACTION_QUEUED
    assert queued.data["character"] == "npc.odo"


def test_odos_reaction_lost_to_combat_is_recorded_as_dropped(v5):
    _, played = v5
    events = [e for r in played.results for e in r.events]
    types = [e.type for e in events]

    [dropped] = [e for e in events if e.type == REACTION_DROPPED]

    # The good buy addressed Odo again; combat starts before his turn.
    assert dropped.data["character"] == "npc.odo"
    assert dropped.data["reason"] == "combat started"
    assert types.index(REACTION_DROPPED) < types.index(COMBAT_START)
