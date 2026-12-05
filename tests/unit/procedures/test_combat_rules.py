from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import DEFEATED, LOCATION, Tag
from tabletop_gm.core.events import Event
from tabletop_gm.core.state import Band
from tabletop_gm.procedures.combat import (
    COMBAT_END,
    COMBAT_START,
    apply_combat_rules,
    fight_is_over,
    fight_location,
    next_turn,
    was_hostile,
)
from tests.unit.effects.helpers import entity, make_state
from tests.unit.procedures.helpers import context

CAVE = {"relations": {LOCATION: "loc.cave"}}


def state(band: Band | None = None):
    return make_state(
        entity("loc.cave", "location"),
        entity("pc.hero", controller="player", attributes={"dex": 14}, **CAVE),
        entity(
            "npc.goblin",
            controller="gm",
            attributes={"dex": 14, "attitude": "hostile"},
            **CAVE,
        ),
        entity(
            "npc.rat",
            controller="gm",
            attributes={"dex": 10, "attitude": "neutral"},
            **CAVE,
        ),
        bands={("pc.hero", "npc.goblin"): band} if band else {},
    )


def test_no_fight_while_the_goblin_is_far():
    assert fight_location(state(), "pc.hero", hostile=False) is None


def test_combat_starts_when_the_goblin_is_near_the_player():
    ctx = context(state(Band.NEAR), Dice(seed=1))

    apply_combat_rules(ctx, "pc.hero", [])

    combat = ctx.state.combat
    assert combat is not None
    assert set(combat.order) == {"pc.hero", "npc.goblin", "npc.rat"}
    assert combat.current == combat.order[0] and combat.round == 1
    assert [e.kind for e in ctx.events] == ["initiative", COMBAT_START]


def test_a_hostile_action_starts_combat_where_the_actor_is():
    attack = Event(
        id="t1.e0", turn=1, kind="resolution", data={"procedure": "attack"}
    )

    assert was_hostile([attack])
    assert fight_location(state(), "pc.hero", hostile=True) == "loc.cave"


def test_damage_is_a_hostile_action_but_moving_is_not():
    damage = Event(id="t1.e0", turn=1, kind="effect.damage")
    move = Event(id="t1.e1", turn=1, kind="effect.move")

    assert was_hostile([damage]) and not was_hostile([move])


def test_combat_ends_when_the_goblin_is_defeated():
    ctx = context(state(Band.NEAR), Dice(seed=1))
    apply_combat_rules(ctx, "pc.hero", [])
    goblin = ctx.state.get("npc.goblin")
    ctx.state.replace(goblin.with_tags(Tag(name=DEFEATED)))

    assert fight_is_over(ctx.state)
    apply_combat_rules(ctx, "pc.hero", [])

    assert ctx.state.combat is None
    assert ctx.events[-1].kind == COMBAT_END


def test_combat_goes_on_while_the_goblin_can_fight():
    ctx = context(state(Band.NEAR), Dice(seed=1))
    apply_combat_rules(ctx, "pc.hero", [])

    apply_combat_rules(ctx, "pc.hero", [])

    assert ctx.state.combat is not None


def test_next_turn_skips_the_defeated():
    ctx = context(
        state(Band.NEAR), Dice(replay=[15, 10, 5])
    )  # goblin, rat, hero
    apply_combat_rules(ctx, "pc.hero", [])
    assert ctx.state.combat.order == ("npc.goblin", "npc.rat", "pc.hero")
    ctx.state.replace(ctx.state.get("npc.rat").with_tags(Tag(name=DEFEATED)))

    advanced = next_turn(ctx)

    assert advanced.current == "pc.hero"
