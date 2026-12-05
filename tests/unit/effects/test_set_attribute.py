import pytest

from tests.unit.effects.helpers import (
    apply,
    context,
    entity,
    make_state,
    refused,
)


def state():
    return make_state(
        entity(
            "npc.odo", attributes={"hp": 5, "max_hp": 8, "attitude": "friendly"}
        ),
        entity("feat.gate", "feature", attributes={"open": False}),
    )


def test_set_attribute_opens_the_gate():
    ctx = context(state())

    result = apply(
        ctx, "set_attribute", entity="feat.gate", name="open", value=True
    )

    assert ctx.state.get("feat.gate").attributes["open"] is True
    assert (result.data["before"], result.data["after"]) == (False, True)


@pytest.mark.parametrize("hp", [-5, -1, 0, 1, 7, 8, 9, 100])
def test_hp_never_leaves_0_to_max_hp(hp):
    ctx = context(state())
    if 0 <= hp <= 8:
        apply(ctx, "set_attribute", entity="npc.odo", name="hp", value=hp)
        assert ctx.state.get("npc.odo").number("hp") == hp
    else:
        assert (
            refused(
                ctx, "set_attribute", entity="npc.odo", name="hp", value=hp
            ).refusal.reason
            == "out_of_bounds"
        )
        assert ctx.state.get("npc.odo").number("hp") == 5


@pytest.mark.parametrize(
    ("attitude", "allowed"),
    [
        ("hostile", True),
        ("friendly", True),
        ("furious", False),
        ("Hostile", False),
    ],
)
def test_attitude_stays_on_the_scale(attitude, allowed):
    ctx = context(state())
    if allowed:
        apply(
            ctx,
            "set_attribute",
            entity="npc.odo",
            name="attitude",
            value=attitude,
        )
        assert ctx.state.get("npc.odo").attributes["attitude"] == attitude
    else:
        refusal = refused(
            ctx,
            "set_attribute",
            entity="npc.odo",
            name="attitude",
            value=attitude,
        )
        assert refusal.refusal.reason == "out_of_bounds"


@pytest.mark.parametrize("value", [1, "yes", "true"])
def test_open_stays_a_boolean(value):
    refusal = refused(
        context(state()),
        "set_attribute",
        entity="feat.gate",
        name="open",
        value=value,
    )

    assert refusal.refusal.reason == "out_of_bounds"


def test_an_unknown_attribute_is_refused():
    refusal = refused(
        context(state()),
        "set_attribute",
        entity="feat.gate",
        name="locked",
        value=True,
    )

    assert refusal.refusal.reason == "unknown_attribute"
