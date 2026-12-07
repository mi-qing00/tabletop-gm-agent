from tabletop_gm.core.entity import LOCATION, WIELDING
from tests.unit.effects.helpers import (
    apply,
    context,
    entity,
    make_state,
    refused,
)

SQUARE = {"relations": {LOCATION: "loc.square"}}


def state(**odo_fields):
    return make_state(
        entity("loc.square", "location"),
        entity("loc.cave", "location"),
        entity("pc.hero", **SQUARE),
        entity("npc.odo", inventory=["item.sword"], **{**SQUARE, **odo_fields}),
        entity("npc.goblin", relations={LOCATION: "loc.cave"}),
        entity("item.sword", "item"),
        entity("item.coin", "item", relations={LOCATION: "loc.square"}),
        entity("item.bone", "item", relations={LOCATION: "loc.cave"}),
        entity("feat.well", "feature", **SQUARE),
    )


def test_transfer_between_inventories():
    ctx = context(state())

    result = apply(ctx, "transfer", item="item.sword", to="pc.hero")

    assert ctx.state.get("pc.hero").inventory == ("item.sword",)
    assert ctx.state.get("npc.odo").inventory == ()
    assert result.data == {
        "item": "item.sword",
        "from": "npc.odo",
        "to": "pc.hero",
    }


def test_giving_away_a_wielded_item_stops_wielding_it():
    ctx = context(
        state(relations={LOCATION: "loc.square", WIELDING: "item.sword"})
    )

    apply(ctx, "transfer", item="item.sword", to="pc.hero")

    assert WIELDING not in ctx.state.get("npc.odo").relations


def test_picking_up_from_the_ground():
    ctx = context(state())

    apply(ctx, "transfer", item="item.coin", to="pc.hero")

    assert ctx.state.holder_of("item.coin") == "pc.hero"
    assert ctx.state.location_of("item.coin") is None


def test_dropping_onto_the_ground():
    ctx = context(state())

    apply(ctx, "transfer", item="item.sword", to="loc.square")

    assert ctx.state.holder_of("item.sword") is None
    assert ctx.state.where_is("item.sword") == "loc.square"


def test_dropping_an_item_nobody_holds_is_refused():
    refusal = refused(
        context(state()), "transfer", item="item.coin", to="loc.square"
    )

    assert refusal.refusal.reason == "not_held"


def test_dropping_somewhere_else_is_refused():
    refusal = refused(
        context(state()), "transfer", item="item.sword", to="loc.cave"
    )

    assert refusal.refusal.reason == "not_here"


def test_taking_from_someone_elsewhere_is_refused():
    refusal = refused(
        context(state()), "transfer", item="item.sword", to="npc.goblin"
    )

    assert refusal.refusal.reason == "not_here"


def test_picking_up_from_another_location_is_refused():
    refusal = refused(
        context(state()), "transfer", item="item.bone", to="pc.hero"
    )

    assert refusal.refusal.reason == "not_here"


def test_taking_what_one_holds_is_refused():
    refusal = refused(
        context(state()), "transfer", item="item.sword", to="npc.odo"
    )

    assert refusal.refusal.reason == "already_held"


def test_only_items_move():
    refusal = refused(
        context(state()), "transfer", item="npc.odo", to="pc.hero"
    )

    assert refusal.refusal.reason == "not_an_item"


def test_features_cannot_hold_items():
    refusal = refused(
        context(state()), "transfer", item="item.sword", to="feat.well"
    )

    assert refusal.refusal.reason == "cannot_hold"
