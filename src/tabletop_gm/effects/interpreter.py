"""Runs an effect tree. Authored actions and adjudicated rulings end up here.

Nodes so far: a leaf (`{"effect": name, "params": {...}}`) and
`{"sequence": [nodes]}`. `resolve` (run a procedure, branch on its outcome)
is added with the procedures.
"""

from typing import Any

from pydantic import BaseModel, ValidationError

from tabletop_gm.core.context import Context
from tabletop_gm.effects.base import EFFECTS, EffectResult, Refusal


class TreeRefused(Exception):
    """An effect in the tree refused to run.

    Attributes:
        refusal: Why it refused.
        node: The node that refused.
    """

    def __init__(self, refusal: Refusal, node: dict[str, Any]) -> None:
        """Creates the error from a refusal and the node that caused it.

        Args:
            refusal: Why the effect refused.
            node: The node that refused.
        """
        super().__init__(refusal.message)
        self.refusal = refusal
        self.node = node


def run(tree: dict[str, Any], ctx: Context) -> list[EffectResult]:
    """Runs every node of a tree in order.

    Args:
        tree: The effect tree.
        ctx: The turn's context; its working state is changed.

    Returns:
        One result per leaf, in order.

    Raises:
        TreeRefused: If any effect refuses. Design: the error propagates so
            the turn's transaction rolls back whole (ADR 0005).
    """
    if "sequence" in tree:
        results: list[EffectResult] = []
        for node in tree["sequence"]:
            results.extend(run(node, ctx))
        return results
    return [_run_leaf(tree, ctx)]


def _run_leaf(node: dict[str, Any], ctx: Context) -> EffectResult:
    name = node.get("effect")
    if not isinstance(name, str) or name not in EFFECTS:
        raise TreeRefused(
            Refusal(
                reason="unknown_effect", message=f"no effect named {name!r}"
            ),
            node,
        )
    handler = EFFECTS.get(name)
    try:
        params: BaseModel = handler.Params.model_validate(
            node.get("params", {})
        )
    except ValidationError as error:
        message = str(error.errors()[0]["msg"])
        raise TreeRefused(
            Refusal(reason="bad_params", message=message), node
        ) from None
    refusal = handler.validate(ctx, params)
    if refusal is not None:
        raise TreeRefused(refusal, node)
    applied = handler.apply(ctx, params)
    for entity in applied.changed:
        ctx.state.replace(entity)
    ctx.record(f"effect.{handler.name}", applied.result.data)
    return applied.result
