"""Who takes part in a fight (ADR 0024)."""

from tabletop_gm.core.entity import LOCATION
from tabletop_gm.core.space.grid import Grid
from tabletop_gm.procedures.participation import (
    participants,
    would_start_combat,
)
from tests.unit.effects.helpers import entity, make_state
from tests.unit.procedures.helpers import RULES

CAVE = {"relations": {LOCATION: "loc.cave"}}


def state(*others):
    return make_state(
        entity("loc.cave", "location", size=[80, 20]),
        entity("pc.hero", controller="player", position=(0, 0), **CAVE),
        *others,
    )


def gm(entity_id: str, at, attitude: str = "hostile"):
    return entity(
        entity_id,
        controller="gm",
        attributes={"attitude": attitude},
        position=at,
        **CAVE,
    )


def screen(at):
    return entity(
        "feat.screen",
        "feature",
        position=at,
        size=[5, 20],
        blocks={"sight": True},
        **CAVE,
    )


def test_a_neutral_character_nearby_does_not_join():
    s = state(gm("npc.rat", (10, 0), "neutral"))

    assert participants(s, RULES, "loc.cave") == ["pc.hero"]


def test_a_hostile_character_beyond_30_ft_does_not_join():
    s = state(gm("npc.goblin", (35, 0)))

    assert participants(s, RULES, "loc.cave") == ["pc.hero"]


def test_a_hostile_character_that_cannot_see_does_not_join():
    s = state(gm("npc.goblin", (20, 0)), screen((10, 0)))

    assert participants(s, RULES, "loc.cave") == ["pc.hero"]


def test_joining_anchors_on_player_characters_not_on_other_joiners():
    s = state(gm("npc.goblin", (25, 0)), gm("npc.scout", (45, 0)))

    assert participants(s, RULES, "loc.cave") == ["npc.goblin", "pc.hero"]


def test_a_goblin_that_sees_only_an_attacked_rat_does_not_join():
    # The screen hides the hero from the goblin; the goblin sees the rat.
    s = state(
        gm("npc.rat", (25, 0), "neutral"),
        gm("npc.goblin", (25, 15)),
        entity(
            "feat.screen",
            "feature",
            position=(15, 10),
            size=[5, 10],
            blocks={"sight": True},
            **CAVE,
        ),
    )

    who = participants(s, RULES, "loc.cave", targets=["npc.rat"])

    assert who == ["npc.rat", "pc.hero"]


def test_a_target_takes_part_wherever_it_is():
    s = state(gm("npc.archer", (75, 0), "neutral"))

    who = participants(s, RULES, "loc.cave", targets=["npc.archer"])

    assert who == ["npc.archer", "pc.hero"]


def test_a_square_starts_combat_when_a_hostile_sees_it_within_30_ft():
    s = state(gm("npc.goblin", (40, 0)), screen((20, 0)))
    grid = Grid.build(s, "loc.cave")

    assert not would_start_combat(s, RULES, grid, "pc.hero", (5, 0))
    assert not would_start_combat(s, RULES, grid, "pc.hero", (15, 0))
    assert would_start_combat(s, RULES, grid, "pc.hero", (30, 0))
