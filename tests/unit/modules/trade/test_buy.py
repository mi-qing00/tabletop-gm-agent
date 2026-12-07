"""Running `buy`: trade's effects in one command (ADR 0022)."""

import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.transaction import CommandTransaction
from tabletop_gm.effects.commands import instantiate
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.interpreter import TreeRefused, run
from tests.unit.effects.helpers import RULES
from tests.unit.ruleset.test_commands import BUY, state


def buy(test_state, **args):
    tree = instantiate(BUY, {"actor": "pc.hero", **args}, test_state)
    tx = CommandTransaction(test_state, Dice(seed=1))
    run(tree, EffectContext.within(tx.context, RULES))
    return tx.commit().state


def test_buying_moves_the_coins_and_the_item():
    after = buy(state(), item="item.sword")

    assert after.get("pc.hero").number("coins") == 0
    assert after.get("npc.odo").number("coins") == 10
    assert after.holder_of("item.sword") == "pc.hero"


def test_buying_with_too_few_coins_is_refused_and_changes_nothing():
    before = state(coins=9)
    tree = instantiate(BUY, {"actor": "pc.hero", "item": "item.sword"}, before)
    tx = CommandTransaction(before, Dice(seed=1))

    with pytest.raises(TreeRefused) as refused:
        run(tree, EffectContext.within(tx.context, RULES))

    assert refused.value.refusal.reason == "not_enough_coins"
    assert tx.rollback() is before
    assert before.get("pc.hero").number("coins") == 9
    assert before.holder_of("item.sword") == "npc.odo"
