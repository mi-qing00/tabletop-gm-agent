import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.resolution import Verdict
from tabletop_gm.core.transaction import CommandTransaction
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.interpreter import TreeRefused, resolutions_in, run
from tabletop_gm.effects.tree import parse_tree
from tabletop_gm.procedures.base import branch_problems
from tests.unit.effects.helpers import entity, make_state
from tests.unit.procedures.helpers import RULES, context, resolve


def state():
    return make_state(entity("pc.hero"))


def test_automatic_succeeds_without_rolling():
    dice = Dice(seed=1)
    ctx = context(state(), dice)

    run(parse_tree(resolve("automatic", actor="pc.hero")), ctx)

    [resolution] = resolutions_in(ctx)
    assert resolution.verdict == Verdict.SUCCESS
    assert resolution.rolls == () and dice.rolled == []


def test_automatic_refuses_an_unknown_target():
    with pytest.raises(TreeRefused) as refused:
        run(
            parse_tree(
                resolve("automatic", actor="pc.hero", target="npc.nobody")
            ),
            context(state(), Dice(seed=1)),
        )

    assert refused.value.refusal.reason == "unknown_target"


def test_an_unknown_procedure_is_refused():
    with pytest.raises(TreeRefused) as refused:
        run(
            parse_tree(resolve("haggle", actor="pc.hero")),
            context(state(), Dice(seed=1)),
        )

    assert refused.value.refusal.reason == "unknown_procedure"


def test_a_tree_with_no_procedure_runner_refuses_resolve_nodes():
    ctx = EffectContext.within(
        CommandTransaction(state(), Dice(seed=1)).context, RULES
    )

    with pytest.raises(TreeRefused) as refused:
        run(parse_tree(resolve("automatic", actor="pc.hero")), ctx)

    assert refused.value.refusal.reason == "unknown_procedure"


def test_a_settling_procedure_needs_both_branches():
    # Design: the stakes are fixed before the roll (ADR 0003); branches are
    # optional in the tree only for a delegating procedure (ADR 0026).
    tree = resolve("automatic", actor="pc.hero")
    del tree["on_failure"]

    [problem] = branch_problems(parse_tree(tree))

    assert "'automatic' needs both on_success and on_failure" in problem
