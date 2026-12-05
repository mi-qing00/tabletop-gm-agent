"""Runs an effect tree. Authored actions and adjudicated rulings end up here.

Design: the interpreter is a `match` over typed node types, so pyright checks
every node kind is handled (ADR 0015).
"""

from pydantic import BaseModel, ValidationError

from tabletop_gm.effects.base import EFFECTS, Applied, EffectResult, Refusal
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.tree import Leaf, Node, Sequence


class TreeRefused(Exception):
    """An effect in the tree refused to run.

    Attributes:
        refusal: Why it refused.
        node: The node that refused.
    """

    def __init__(self, refusal: Refusal, node: Leaf) -> None:
        """Creates the error from a refusal and the node that caused it.

        Args:
            refusal: Why the effect refused.
            node: The node that refused.
        """
        super().__init__(refusal.message)
        self.refusal = refusal
        self.node = node


def run(tree: Node, ctx: EffectContext) -> list[EffectResult]:
    """Runs every node of a tree in order.

    Args:
        tree: A parsed effect tree (see `parse_tree`).
        ctx: The turn's context; its working state is changed.

    Returns:
        One result per leaf, in order.

    Raises:
        TreeRefused: If any effect refuses. Design: the error propagates so
            the turn's transaction rolls back whole (ADR 0005).
    """
    match tree:
        case Sequence(steps=steps):
            results: list[EffectResult] = []
            for step in steps:
                results.extend(run(step, ctx))
            return results
        case Leaf():
            return [_run_leaf(tree, ctx)]


def _run_leaf(node: Leaf, ctx: EffectContext) -> EffectResult:
    if node.effect not in EFFECTS:
        refusal = Refusal(
            reason="unknown_effect", message=f"no effect named {node.effect!r}"
        )
        raise TreeRefused(refusal, node)
    handler = EFFECTS.get(node.effect)
    try:
        params: BaseModel = handler.Params.model_validate(node.params)
    except ValidationError as error:
        message = str(error.errors()[0]["msg"])
        raise TreeRefused(
            Refusal(reason="bad_params", message=message), node
        ) from None
    refusal = handler.validate(ctx, params)
    if refusal is not None:
        raise TreeRefused(refusal, node)
    applied = handler.apply(ctx, params)
    _swap_in(applied, ctx)
    ctx.record(f"effect.{handler.name}", applied.result.data)
    return applied.result


def _swap_in(applied: Applied, ctx: EffectContext) -> None:
    # Design: effects return copies; the interpreter swaps them into the
    # turn's working state (ADR 0014). Entities first, so a band set after a
    # move sees the new location.
    for entity in applied.changed:
        ctx.state.replace(entity)
    for change in applied.bands:
        if change.band is None:
            ctx.state.clear_band(change.first, change.second)
        else:
            ctx.state.set_band(change.first, change.second, change.band)
