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
        entity("pc.hero", attributes={"coins": 10}),
        entity("npc.odo", attributes={"coins": 0}),
    )


@pytest.mark.parametrize("amount", [0, 4, 10])
def test_pay_moves_coins(amount):
    ctx = context(state())

    apply(ctx, "pay", payer="pc.hero", payee="npc.odo", amount=amount)

    assert ctx.state.get("pc.hero").number("coins") == 10 - amount
    assert ctx.state.get("npc.odo").number("coins") == amount


def test_paying_too_much_is_refused():
    refusal = refused(
        context(state()), "pay", payer="pc.hero", payee="npc.odo", amount=11
    ).refusal

    assert refusal.reason == "not_enough_coins"
    assert refusal.details == {"has": 10, "needs": 11}


def test_paying_oneself_changes_nothing():
    ctx = context(state())

    apply(ctx, "pay", payer="pc.hero", payee="pc.hero", amount=3)

    assert ctx.state.get("pc.hero").number("coins") == 10


def test_paying_an_unknown_payee_is_refused():
    refusal = refused(
        context(state()), "pay", payer="pc.hero", payee="npc.nobody", amount=1
    )

    assert refusal.refusal.reason == "unknown_target"
