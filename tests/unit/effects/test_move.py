"""The move effect: paths for its three intents (ADR 0029)."""

import pytest

from tabletop_gm.core.entity import LOCATION
from tabletop_gm.core.space.distance import feet_between
from tabletop_gm.core.turns import TurnOrder, Used
from tests.unit.effects.helpers import (
    apply,
    context,
    entity,
    make_state,
    refused,
)

GATE_OPEN = {
    "attribute": {"entity": "feat.gate", "name": "open", "equals": True}
}
ROAD = {LOCATION: "loc.gate_road"}


def world(hero_at=(55, 15), odo_at=(10, 15), *extra):
    """A road 60 by 30 ft between the square (west) and the cave (east)."""
    road = entity(
        "loc.gate_road",
        "location",
        size=[60, 30],
        exits={
            "west": {"to": "loc.square", "at": [0, 15]},
            "east": {
                "to": "loc.cave",
                "at": [55, 15],
                "requires": GATE_OPEN,
                "blocked_by": "feat.gate",
            },
        },
    )
    return make_state(
        entity(
            "loc.square",
            "location",
            size=[40, 40],
            exits={"east": {"to": "loc.gate_road", "at": [35, 20]}},
        ),
        road,
        entity(
            "loc.cave",
            "location",
            size=[60, 40],
            exits={"west": {"to": "loc.gate_road", "at": [0, 20]}},
        ),
        entity(
            "pc.hero", controller="player", position=hero_at, relations=ROAD
        ),
        entity("npc.odo", position=odo_at, relations=ROAD),
        entity(
            "npc.goblin",
            position=(50, 20),
            relations={LOCATION: "loc.cave"},
        ),
        entity(
            "feat.gate",
            "feature",
            attributes={"open": False},
            position=(55, 10),
            relations=ROAD,
        ),
        *extra,
    )


def in_combat(state, feet_left: int):
    state.turn_order = TurnOrder(
        mode="combat",
        order=("pc.hero", "npc.odo"),
        current="pc.hero",
        used=Used(feet_allowed=30, feet_moved=30 - feet_left),
    )
    return state


def test_moving_toward_stops_within_reach_and_records_the_path():
    ctx = context(world(hero_at=(40, 15)))

    result = apply(ctx, "move", mover="pc.hero", toward="npc.odo")

    end = ctx.state.get("pc.hero").position
    assert feet_between(end, (10, 15)) == 5
    assert result.data["path"][-1] == list(end)
    assert len(result.data["path"]) == 5
    assert {k: v for k, v in result.data.items() if k != "path"} == {
        "mover": "pc.hero",
        "toward": "npc.odo",
        "start": [40, 15],
        "feet": 25,
        "stopped_short": False,
    }


def test_out_of_combat_there_is_no_budget():
    ctx = context(world(hero_at=(55, 15), odo_at=(0, 15)))

    result = apply(ctx, "move", mover="pc.hero", toward="npc.odo")

    assert result.data["feet"] == 50 and not result.data["stopped_short"]


def test_in_combat_the_move_stops_short_at_the_feet_left():
    ctx = context(in_combat(world(hero_at=(55, 15), odo_at=(0, 15)), 20))

    result = apply(ctx, "move", mover="pc.hero", toward="npc.odo")

    assert result.data["feet"] == 20 and result.data["stopped_short"]
    assert feet_between(ctx.state.get("pc.hero").position, (55, 15)) == 20


def test_a_cut_path_does_not_end_on_an_ally():
    # A one-square corridor: an ally stands where 10 ft runs out, so the
    # hero passes no farther than the square before.
    ally = entity("npc.ally", position=(45, 0), relations=ROAD)
    corridor = entity(
        "loc.gate_road", "location", size=[60, 5], exits={}
    )
    state = in_combat(world((55, 0), (0, 0), ally), 10)
    state.replace(corridor)
    ctx = context(state)

    result = apply(ctx, "move", mover="pc.hero", toward="npc.odo")

    assert result.data["path"] == [[50, 0]] and result.data["feet"] == 5


def test_by_default_a_move_never_stops_early():
    ctx = context(world(hero_at=(55, 15), odo_at=(0, 15)))

    result = apply(ctx, "move", mover="pc.hero", toward="npc.odo")

    assert result.data["feet"] == 50 and not result.data["stopped_short"]


def test_a_move_stops_where_the_context_says_stop():
    ctx = context(world(hero_at=(55, 15), odo_at=(0, 15)))
    ctx.stop_moving = lambda state, mover, square: square[0] == 40

    result = apply(ctx, "move", mover="pc.hero", toward="npc.odo")

    assert result.data["path"][-1][0] == 40
    assert result.data["stopped_short"] is True


def test_moving_with_no_feet_left_is_refused():
    ctx = context(in_combat(world(), 0))

    refusal = refused(ctx, "move", mover="pc.hero", toward="npc.odo")

    assert refusal.refusal.reason == "no_movement_left"


def test_moving_toward_someone_within_reach_is_refused():
    ctx = context(world(hero_at=(15, 15)))

    refusal = refused(ctx, "move", mover="pc.hero", toward="npc.odo")

    assert refusal.refusal.reason == "already_there"


def test_moving_toward_someone_walled_off_finds_no_path():
    wall = entity(
        "feat.wall",
        "feature",
        position=(30, 0),
        size=[5, 30],
        blocks={"movement": True},
        relations=ROAD,
    )
    ctx = context(world((55, 20), (10, 15), wall))

    refusal = refused(ctx, "move", mover="pc.hero", toward="npc.odo")

    assert refusal.refusal.reason == "no_path"


def test_moving_away_goes_to_the_farthest_square():
    ctx = context(world(hero_at=(20, 15)))

    result = apply(ctx, "move", mover="pc.hero", away_from="npc.odo")

    assert result.data["away_from"] == "npc.odo"
    assert ctx.state.get("pc.hero").position[0] == 55


def test_moving_away_in_combat_is_cut_and_stops_short():
    ctx = context(in_combat(world(hero_at=(20, 15)), 10))

    result = apply(ctx, "move", mover="pc.hero", away_from="npc.odo")

    assert result.data["feet"] == 10 and result.data["stopped_short"]


def test_moving_away_from_a_corner_is_already_there():
    ctx = context(world(hero_at=(55, 0), odo_at=(0, 25)))

    refusal = refused(ctx, "move", mover="pc.hero", away_from="npc.odo")

    assert refusal.refusal.reason == "already_there"


@pytest.mark.parametrize(
    ("params", "reason"),
    [
        ({"toward": "npc.goblin"}, "different_location"),
        ({"toward": "pc.hero"}, "cannot_approach_self"),
        ({"away_from": "npc.nobody"}, "unknown_target"),
        ({"toward": "npc.odo", "through": "west"}, "bad_params"),
        ({"through": "north"}, "unknown_exit"),
    ],
)
def test_moves_that_make_no_sense_are_refused(params, reason):
    refusal = refused(context(world()), "move", mover="pc.hero", **params)

    assert refusal.refusal.reason == reason


def test_going_through_an_exit_walks_there_then_arrives_on_its_partner():
    ctx = context(world(hero_at=(20, 15)))

    result = apply(ctx, "move", mover="pc.hero", through="west")

    hero = ctx.state.get("pc.hero")
    assert ctx.state.location_of("pc.hero") == "loc.square"
    assert hero.position == (35, 20)
    assert result.data["feet"] == 20
    assert (result.data["from"], result.data["to"]) == (
        "loc.gate_road",
        "loc.square",
    )
    assert result.data["arrived_at"] == [35, 20]


def test_arriving_on_an_occupied_exit_takes_the_nearest_free_square():
    sentry = entity(
        "npc.sentry", position=(35, 20), relations={LOCATION: "loc.square"}
    )
    ctx = context(world((5, 15), (30, 15), sentry))

    apply(ctx, "move", mover="pc.hero", through="west")

    assert ctx.state.get("pc.hero").position == (35, 15)


def test_an_exit_out_of_reach_this_turn_is_not_taken():
    ctx = context(in_combat(world(hero_at=(40, 15)), 10))

    result = apply(ctx, "move", mover="pc.hero", through="west")

    assert ctx.state.location_of("pc.hero") == "loc.gate_road"
    assert feet_between(ctx.state.get("pc.hero").position, (40, 15)) == 10
    assert result.data["stopped_short"] and "to" not in result.data


def test_the_closed_gate_blocks_the_way_east_until_opened():
    ctx = context(world())

    refusal = refused(ctx, "move", mover="pc.hero", through="east").refusal

    assert refusal.reason == "exit_blocked"
    assert refusal.details["blocked_by"] == "feat.gate"
    assert refusal.details["failed"]["type"] == "attribute"
    assert refusal.details["failed"]["requirement"] == GATE_OPEN

    apply(ctx, "set_attribute", entity="feat.gate", name="open", value=True)
    apply(ctx, "move", mover="pc.hero", through="east")

    assert ctx.state.location_of("pc.hero") == "loc.cave"
    # The cave's exit back west is at [0, 20], so that is where they stand.
    assert ctx.state.get("pc.hero").position == (0, 20)


def test_leaving_a_location_without_a_grid_is_immediate():
    hut = entity("loc.hut", "location", exits={"out": {"to": "loc.cave"}})
    hero = entity(
        "pc.hero", controller="player", relations={LOCATION: "loc.hut"}
    )
    cave = entity(
        "loc.cave",
        "location",
        size=[20, 20],
        exits={"in": {"to": "loc.hut", "at": [0, 10]}},
    )
    ctx = context(make_state(hut, hero, cave))

    result = apply(ctx, "move", mover="pc.hero", through="out")

    assert result.data["path"] == [] and result.data["start"] is None
    assert ctx.state.get("pc.hero").position == (0, 10)
