from tabletop_gm.core.turns import TurnOrder, Used
from tests.unit.effects.helpers import (
    apply,
    context,
    entity,
    make_state,
    refused,
)


def in_combat(state):
    state.turn_order = TurnOrder(
        mode="combat",
        order=("npc.odo",),
        current="npc.odo",
        used=Used(feet_allowed=30),
    )
    return state


def test_set_tag_adds_a_defined_tag():
    ctx = context(in_combat(make_state(entity("npc.odo"))))

    apply(
        ctx,
        "set_tag",
        entity="npc.odo",
        tag="charmed",
        source="npc.odo",
        until_round=4,
    )

    [tag] = ctx.state.get("npc.odo").tags
    assert (tag.name, tag.source, tag.until_round) == ("charmed", "npc.odo", 4)


def test_set_tag_replaces_a_tag_of_the_same_name():
    ctx = context(
        in_combat(
            make_state(
                entity("npc.odo", tags=[{"name": "charmed", "until_round": 2}])
            )
        )
    )

    apply(ctx, "set_tag", entity="npc.odo", tag="charmed", until_round=9)

    assert [t.until_round for t in ctx.state.get("npc.odo").tags] == [9]


def test_set_tag_refuses_an_unknown_tag():
    refusal = refused(
        context(make_state(entity("npc.odo"))),
        "set_tag",
        entity="npc.odo",
        tag="sleepy",
    )

    assert refusal.refusal.reason == "unknown_tag"


def test_set_tag_refuses_an_unknown_entity():
    refusal = refused(
        context(make_state()), "set_tag", entity="npc.odo", tag="charmed"
    )

    assert refusal.refusal.reason == "unknown_target"


def test_a_duration_outside_combat_is_refused():
    refusal = refused(
        context(make_state(entity("npc.odo"))),
        "set_tag",
        entity="npc.odo",
        tag="charmed",
        until_round=3,
    )

    assert refusal.refusal.reason == "no_duration_outside_combat"


def test_a_tag_without_a_duration_needs_no_combat():
    ctx = context(make_state(entity("npc.odo")))

    apply(ctx, "set_tag", entity="npc.odo", tag="charmed")

    assert ctx.state.get("npc.odo").has_tag("charmed")
