from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import DEFEATED, LOCATION, Tag
from tabletop_gm.core.events import Event
from tabletop_gm.core.state import Band
from tabletop_gm.procedures.combat import (
    COMBAT_END,
    COMBAT_START,
    TAG_EXPIRED,
    apply_combat_rules,
    fight_is_over,
    fight_location,
    harmful_targets_in,
    next_turn,
    participants,
    turn_hostile,
    was_harmful,
)
from tests.unit.effects.helpers import entity, make_state
from tests.unit.procedures.helpers import context

CAVE = {"relations": {LOCATION: "loc.cave"}}


def state(
    band: Band | None = None,
    rat: str = "neutral",
    rat_to_goblin: Band | None = None,
):
    bands = {}
    if band is not None:
        bands[("pc.hero", "npc.goblin")] = band
    if rat_to_goblin is not None:
        bands[("npc.rat", "npc.goblin")] = rat_to_goblin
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
            attributes={"dex": 10, "attitude": rat},
            **CAVE,
        ),
        bands=bands,
    )


def test_no_fight_while_the_goblin_is_far():
    assert fight_location(state(), "pc.hero", harmful=False) is None


def test_combat_starts_when_the_goblin_is_near_the_player():
    ctx = context(state(Band.NEAR), Dice(seed=1))

    apply_combat_rules(ctx, "pc.hero", [])

    combat = ctx.state.combat
    assert combat is not None
    assert set(combat.order) == {"pc.hero", "npc.goblin"}
    assert combat.current == combat.order[0] and combat.round == 1
    assert [e.kind for e in ctx.events] == ["initiative", COMBAT_START]


def test_a_harmful_action_starts_combat_where_the_actor_is():
    attack = Event(
        id="s1.e0", step=1, kind="resolution", data={"procedure": "attack"}
    )

    assert was_harmful([attack])
    assert fight_location(state(), "pc.hero", harmful=True) == "loc.cave"


def test_damage_is_a_harmful_action_but_moving_is_not():
    damage = Event(id="s1.e0", step=1, kind="effect.damage")
    move = Event(id="s1.e1", step=1, kind="effect.move")

    assert was_harmful([damage]) and not was_harmful([move])


def test_combat_ends_when_the_goblin_is_defeated():
    ctx = context(state(Band.NEAR), Dice(seed=1))
    apply_combat_rules(ctx, "pc.hero", [])
    goblin = ctx.state.get("npc.goblin")
    ctx.state.replace(goblin.with_tags(Tag(name=DEFEATED)))

    assert fight_is_over(ctx.state, ctx.state.combat)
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
        state(Band.NEAR, rat="hostile", rat_to_goblin=Band.NEAR),
        Dice(replay=[15, 10, 5]),
    )  # goblin, rat, hero
    apply_combat_rules(ctx, "pc.hero", [])
    assert ctx.state.combat.order == ("npc.goblin", "npc.rat", "pc.hero")
    ctx.state.replace(ctx.state.get("npc.rat").with_tags(Tag(name=DEFEATED)))

    advanced = next_turn(ctx)

    assert advanced.current == "pc.hero"


def test_a_tag_lasts_until_the_end_of_its_round():
    ctx = context(state(Band.NEAR), Dice(replay=[15, 5]))  # goblin, hero
    apply_combat_rules(ctx, "pc.hero", [])
    hero = ctx.state.get("pc.hero")
    ctx.state.replace(hero.with_tags(Tag(name="charmed", until_round=2)))

    def charmed() -> bool:
        return ctx.state.get("pc.hero").has_tag("charmed")

    # Round 1 ends and round 2 runs; actions in between change nothing.
    for _ in range(3):
        next_turn(ctx)
        for _ in range(4):
            apply_combat_rules(ctx, "pc.hero", [])
        assert charmed()
    assert ctx.state.combat.round == 2

    next_turn(ctx)  # round 2 ends

    assert ctx.state.combat.round == 3 and not charmed()
    [expired] = [e for e in ctx.events if e.kind == TAG_EXPIRED]
    assert expired.data == {"entity": "pc.hero", "tag": "charmed", "round": 2}


def test_a_neutral_creature_nearby_does_not_join():
    assert participants(state(Band.NEAR), "loc.cave") == [
        "pc.hero",
        "npc.goblin",
    ]


def test_a_hostile_creature_far_from_everyone_does_not_join():
    assert participants(state(Band.NEAR, rat="hostile"), "loc.cave") == [
        "pc.hero",
        "npc.goblin",
    ]


def test_a_hostile_creature_near_a_participant_joins_with_it():
    # The rat is far from the hero but near the goblin, which is near the
    # hero: the rule repeats, so both join.
    near = state(Band.NEAR, rat="hostile", rat_to_goblin=Band.NEAR)

    assert participants(near, "loc.cave") == [
        "pc.hero",
        "npc.goblin",
        "npc.rat",
    ]


def resolution(target: str) -> Event:
    return Event(
        id="s1.e0",
        step=1,
        kind="resolution",
        data={"procedure": "attack", "target": target},
    )


def test_a_harmful_action_turns_its_target_hostile():
    ctx = context(state(), Dice(seed=1))

    turned = turn_hostile(ctx, [resolution("npc.rat")])

    assert turned == ["npc.rat"]
    assert ctx.state.get("npc.rat").attributes["attitude"] == "hostile"
    [event] = ctx.events
    assert event.data == {"entity": "npc.rat", "before": "neutral"}


def test_a_target_already_hostile_or_a_player_is_not_turned():
    ctx = context(state(), Dice(seed=1))

    events = [resolution("npc.goblin"), resolution("pc.hero")]

    turned = turn_hostile(ctx, events)

    assert turned == []
    assert ctx.events == []


def test_only_harmful_events_have_harmful_targets():
    move = Event(
        id="s1.e1", step=1, kind="effect.move", data={"target": "npc.rat"}
    )

    assert harmful_targets_in([resolution("npc.rat"), move]) == ["npc.rat"]
