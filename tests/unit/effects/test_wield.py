from tabletop_gm.core.entity import WIELDING
from tests.unit.effects.helpers import (
    apply,
    context,
    entity,
    make_state,
    refused,
)


def state():
    return make_state(
        entity("pc.hero", inventory=["item.sword"]),
        entity("item.sword", "item"),
        entity("item.axe", "item"),
    )


def test_wield_sets_the_relation():
    ctx = context(state())

    result = apply(ctx, "wield", wielder="pc.hero", item="item.sword")

    assert ctx.state.get("pc.hero").relations[WIELDING] == "item.sword"
    assert result.data["before"] is None


def test_wielding_an_item_not_carried_is_refused():
    refusal = refused(
        context(state()), "wield", wielder="pc.hero", item="item.axe"
    )

    assert refusal.refusal.reason == "not_held"
