"""Turns, rounds and mode changes (ADR 0024, ADR 0032)."""

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import DEFEATED, LOCATION, Tag
from tabletop_gm.core.events import Event
from tabletop_gm.procedures.turns import (
    COMBAT_END,
    COMBAT_START,
    TAG_EXPIRED,
    TURN_START,
    apply_mode_rules,
    end_turn,
    ensure_turns,
    harmful_targets_in,
    turn_hostile,
    was_harmful,
)
from tests.unit.effects.helpers import entity, make_state
from tests.unit.procedures.helpers import context

CAVE = {"relations": {LOCATION: "loc.cave"}}


def state(goblin_at=(55, 0), rat: str = "neutral", rat_at=(55, 15)):
    return make_state(
        entity("loc.cave", "location", size=[60, 20]),
        entity(
            "pc.hero",
            controller="player",
            attributes={"dex": 14},
            position=(0, 0),
            **CAVE,
        ),
        entity(
            "npc.goblin",
            controller="gm",
            attributes={"dex": 14, "attitude": "hostile"},
            position=goblin_at,
            **CAVE,
        ),
        entity(
            "npc.rat",
            controller="gm",
            attributes={"dex": 10, "attitude": rat},
            position=rat_at,
            **CAVE,
        ),
    )


def started(*args, dice: Dice | None = None, **kwargs):
    ctx = context(state(*args, **kwargs), dice or Dice(seed=1))
    ensure_turns(ctx)
    apply_mode_rules(ctx, "pc.hero", [])
    return ctx


def test_play_starts_in_freeform_with_the_players():
    ctx = context(state(), Dice(seed=1))

    turns = ensure_turns(ctx)

    assert turns is not None
    assert (turns.mode, turns.order, turns.current) == (
        "freeform",
        ("pc.hero",),
        "pc.hero",
    )
    assert turns.used is None


def test_no_fight_while_the_goblin_is_far():
    ctx = started()

    assert ctx.state.turn_order.mode == "freeform"


def test_combat_starts_when_the_goblin_is_within_30_ft_and_sees_the_hero():
    ctx = started(goblin_at=(25, 0))

    turns = ctx.state.turn_order
    assert turns.mode == "combat"
    assert set(turns.order) == {"pc.hero", "npc.goblin"}
    assert turns.current == turns.order[0] and turns.round == 1
    assert turns.used is not None and turns.used.feet_allowed == 30
    assert set(turns.initiative) == {"pc.hero", "npc.goblin"}
    assert [e.type for e in ctx.events] == ["initiative", COMBAT_START]


def test_a_harmful_command_starts_combat_where_the_actor_is():
    attack = Event(
        id="e1",
        type="resolution",
        data={"procedure": "attack", "target": "npc.rat"},
    )
    # The rat is far from the goblin, so only the target joins.
    ctx = context(state(rat_at=(5, 15)), Dice(seed=1))
    ensure_turns(ctx)

    apply_mode_rules(ctx, "pc.hero", [attack])

    turns = ctx.state.turn_order
    assert turns.mode == "combat"
    assert set(turns.order) == {"pc.hero", "npc.rat"}


def test_damage_is_a_harmful_command_but_moving_is_not():
    damage = Event(id="e1", type="effect.damage")
    move = Event(id="e2", type="effect.move")

    assert was_harmful([damage]) and not was_harmful([move])


def test_combat_ends_when_the_goblin_is_defeated():
    ctx = started(goblin_at=(25, 0))
    goblin = ctx.state.get("npc.goblin")
    ctx.state.replace(goblin.with_tags(Tag(name=DEFEATED)))

    apply_mode_rules(ctx, "pc.hero", [])

    assert ctx.state.turn_order.mode == "freeform"
    assert ctx.events[-1].type == COMBAT_END


def test_combat_goes_on_while_the_goblin_can_fight():
    ctx = started(goblin_at=(25, 0))

    apply_mode_rules(ctx, "pc.hero", [])

    assert ctx.state.turn_order.mode == "combat"


def test_ending_a_turn_skips_the_defeated():
    # Initiative in id order: goblin 15, rat 10, hero 5.
    ctx = started(
        goblin_at=(25, 0),
        rat="hostile",
        rat_at=(30, 0),
        dice=Dice(replay=[15, 10, 5]),
    )
    assert ctx.state.turn_order.order == ("npc.goblin", "npc.rat", "pc.hero")
    ctx.state.replace(ctx.state.get("npc.rat").with_tags(Tag(name=DEFEATED)))

    advanced = end_turn(ctx)

    assert advanced is not None and advanced.current == "pc.hero"
    assert ctx.events[-1].type == TURN_START


def test_a_new_turn_gets_a_fresh_budget():
    ctx = started(goblin_at=(25, 0), dice=Dice(replay=[15, 5]))
    turns = ctx.state.turn_order
    spent = turns.used.model_copy(update={"feet_moved": 30})
    ctx.state.turn_order = turns.model_copy(update={"used": spent})

    advanced = end_turn(ctx)

    assert advanced.current == "pc.hero" and advanced.used.feet_left == 30


def test_a_tag_lasts_until_the_end_of_its_round():
    # Initiative in id order: goblin 15, hero 5.
    ctx = started(goblin_at=(25, 0), dice=Dice(replay=[15, 5]))
    hero = ctx.state.get("pc.hero")
    ctx.state.replace(hero.with_tags(Tag(name="charmed", until_round=2)))

    def charmed() -> bool:
        return ctx.state.get("pc.hero").has_tag("charmed")

    # Round 1 ends and round 2 runs; commands in between change nothing.
    for _ in range(3):
        end_turn(ctx)
        for _ in range(4):
            apply_mode_rules(ctx, "pc.hero", [])
        assert charmed()
    assert ctx.state.turn_order.round == 2

    end_turn(ctx)  # round 2 ends

    assert ctx.state.turn_order.round == 3 and not charmed()
    [expired] = [e for e in ctx.events if e.type == TAG_EXPIRED]
    assert expired.data == {"entity": "pc.hero", "tag": "charmed", "round": 2}


def test_a_timed_tag_ends_with_its_combat():
    # Initiative in id order: goblin 15, hero 5. Round 1 is running.
    ctx = started(goblin_at=(25, 0), dice=Dice(replay=[15, 5]))
    hero = ctx.state.get("pc.hero")
    ctx.state.replace(hero.with_tags(Tag(name="charmed", until_round=3)))
    goblin = ctx.state.get("npc.goblin")
    ctx.state.replace(goblin.with_tags(Tag(name=DEFEATED)))

    apply_mode_rules(ctx, "pc.hero", [])

    assert ctx.state.turn_order.mode == "freeform"
    assert not ctx.state.get("pc.hero").has_tag("charmed")
    [expired] = [e for e in ctx.events if e.type == TAG_EXPIRED]
    assert expired.data == {"entity": "pc.hero", "tag": "charmed", "round": 1}


def test_in_freeform_the_round_wraps_back_to_the_player():
    ctx = context(state(), Dice(seed=1))
    ensure_turns(ctx)

    after = end_turn(ctx)

    assert after.mode == "freeform"
    assert (after.current, after.round) == ("pc.hero", 2)


def resolution(target: str) -> Event:
    return Event(
        id="e1",
        type="resolution",
        data={"procedure": "attack", "target": target},
    )


def test_a_harmful_command_turns_its_target_hostile():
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
    move = Event(id="e2", type="effect.move", data={"target": "npc.rat"})

    assert harmful_targets_in([resolution("npc.rat"), move]) == ["npc.rat"]
