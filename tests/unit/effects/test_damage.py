import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import DEFEATED
from tabletop_gm.core.transaction import CommandTransaction
from tabletop_gm.effects import EFFECTS
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.interpreter import TreeRefused, run
from tabletop_gm.effects.tree import parse_tree
from tests.unit.effects.helpers import RULES, context, refused


def hit(target: str, amount: int) -> dict:
    return {
        "type": "effect",
        "effect": "damage",
        "params": {"target": target, "amount": amount},
    }


def run_data(data, ctx):
    if not isinstance(ctx, EffectContext):
        ctx = EffectContext.within(ctx, RULES)
    return run(parse_tree(data), ctx)


def test_damage_lowers_hp_and_reports_it(state):
    tx = CommandTransaction(state, Dice(seed=1))
    [result] = run_data(hit("npc.goblin", 5), tx.context)
    assert result.data == {
        "target": "npc.goblin",
        "hp_before": 7,
        "hp_after": 2,
        "defeated": False,
    }
    assert tx.context.events[0].type == "effect.damage"


@pytest.mark.parametrize("amount", [0, 1, 7, 8, 100])
def test_hp_never_goes_below_zero(state, amount):
    tx = CommandTransaction(state, Dice(seed=1))
    run_data(hit("npc.goblin", amount), tx.context)
    assert 0 <= tx.context.state.get("npc.goblin").number("hp") <= 7


def test_damage_is_harmful_for_policy_checks():
    assert "harmful" in EFFECTS.get("damage").categories


@pytest.mark.parametrize(
    ("tree", "reason"),
    [
        (hit("npc.nobody", 1), "unknown_target"),
        (hit("feat.gate", 1), "not_damageable"),
        (
            {
                "type": "effect",
                "effect": "damage",
                "params": {"target": "npc.goblin", "amount": -1},
            },
            "bad_params",
        ),
        (
            {"type": "effect", "effect": "explode", "params": {}},
            "unknown_effect",
        ),
    ],
)
def test_refusals_name_their_reason(state, tree, reason):
    tx = CommandTransaction(state, Dice(seed=1))
    with pytest.raises(TreeRefused) as refused:
        run_data(tree, tx.context)
    assert refused.value.refusal.reason == reason


def test_a_refused_step_in_a_sequence_leaves_nothing_behind(state):
    tx = CommandTransaction(state, Dice(seed=1))
    with pytest.raises(TreeRefused):
        run_data(
            {
                "type": "sequence",
                "steps": [hit("npc.goblin", 3), hit("npc.nobody", 1)],
            },
            tx.context,
        )
    assert tx.rollback().get("npc.goblin").number("hp") == 7, (
        "the first hit is undone with the turn"
    )


def test_damage_leaves_the_original_entity_unchanged(state):
    original = state.get("npc.goblin")
    tx = CommandTransaction(state, Dice(seed=1))

    run_data(hit("npc.goblin", 5), tx.context)

    assert original.number("hp") == 7
    working = tx.context.state.get("npc.goblin")
    assert working is not original
    assert working.number("hp") == 2


def test_reaching_zero_hp_adds_defeated(state):
    ctx = context(state)

    [result] = run_data(hit("npc.goblin", 7), ctx)

    assert result.data["defeated"] is True
    assert ctx.state.get("npc.goblin").has_tag(DEFEATED)


def test_above_zero_hp_is_not_defeated(state):
    ctx = context(state)

    run_data(hit("npc.goblin", 6), ctx)

    assert not ctx.state.get("npc.goblin").has_tag(DEFEATED)


def test_a_defeated_target_is_refused(state):
    ctx = context(state)
    run_data(hit("npc.goblin", 7), ctx)

    refusal = refused(ctx, "damage", target="npc.goblin", amount=1)

    assert refusal.refusal.reason == "already_defeated"
