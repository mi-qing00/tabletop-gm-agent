"""`aggressive`: close in on the nearest visible player, then attack."""

from tabletop_gm.behaviours import BEHAVIOURS, CommandChoice
from tabletop_gm.core.entity import DEFEATED, LOCATION, Tag
from tabletop_gm.core.turns import TurnOrder, Used
from tests.unit.effects.helpers import entity, make_state
from tests.unit.procedures.helpers import RULES

CAVE = {"relations": {LOCATION: "loc.cave"}}
aggressive = BEHAVIOURS.get("aggressive")
WALK = CommandChoice(command="walk", args={"toward": "pc.hero"})
ATTACK = CommandChoice(command="attack", args={"target": "pc.hero"})


def state(goblin_at, *extra, wall: bool = False):
    features = []
    if wall:
        # Between the hero and the goblin; blocks sight only.
        features.append(
            entity(
                "feat.screen",
                "feature",
                position=(5, 0),
                size=[5, 5],
                blocks={"sight": True},
                **CAVE,
            )
        )
    return make_state(
        entity("loc.cave", "location", size=[60, 20]),
        entity("pc.hero", controller="player", position=(0, 0), **CAVE),
        entity("npc.goblin", controller="gm", position=goblin_at, **CAVE),
        *features,
        *extra,
    )


def test_aggressive_walks_until_in_reach_then_attacks():
    assert aggressive(state((20, 0)), "npc.goblin", RULES) == WALK
    assert aggressive(state((10, 0)), "npc.goblin", RULES) == WALK
    assert aggressive(state((5, 0)), "npc.goblin", RULES) == ATTACK


def test_aggressive_ends_its_turn_when_it_sees_no_player():
    hidden = state((10, 0), wall=True)

    assert aggressive(hidden, "npc.goblin", RULES) is None


def test_aggressive_targets_the_nearest_player_it_can_see():
    # The hero is nearer but behind the screen; Aaron is in plain view.
    aaron = entity("pc.aaron", controller="player", position=(40, 0), **CAVE)

    chosen = aggressive(state((10, 0), aaron, wall=True), "npc.goblin", RULES)

    assert chosen == CommandChoice(command="walk", args={"toward": "pc.aaron"})


def test_equally_near_players_are_chosen_by_id():
    aaron = entity("pc.aaron", controller="player", position=(40, 0), **CAVE)

    chosen = aggressive(state((20, 0), aaron), "npc.goblin", RULES)

    assert chosen == CommandChoice(command="walk", args={"toward": "pc.aaron"})


def test_aggressive_picks_the_nearest_player():
    other = entity(
        "pc.aaron", controller="player", position=(55, 15), **CAVE
    )

    chosen = aggressive(state((20, 0), other), "npc.goblin", RULES)

    assert chosen == WALK


def test_aggressive_ignores_defeated_players_and_rests_without_targets():
    s = state((5, 0))
    s.replace(s.get("pc.hero").with_tags(Tag(name=DEFEATED)))

    assert aggressive(s, "npc.goblin", RULES) is None


def on_its_turn(goblin_at, used: Used):
    s = state(goblin_at)
    s.turn_order = TurnOrder(
        mode="combat",
        order=("npc.goblin", "pc.hero"),
        current="npc.goblin",
        used=used,
    )
    return aggressive(s, "npc.goblin", RULES)


def test_aggressive_stops_when_its_turn_cannot_pay():
    acted = Used(feet_allowed=30, actions_used=1)
    moved = Used(feet_allowed=30, feet_moved=30)

    assert on_its_turn((5, 0), acted) is None
    assert on_its_turn((20, 0), moved) is None
    assert on_its_turn((5, 0), moved) == ATTACK
