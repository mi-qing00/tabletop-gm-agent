"""Runs an effect tree. Authored actions and adjudicated rulings both end up here.

Nodes so far: a leaf (`{"effect": name, "params": {...}}`) and `{"sequence": [nodes]}`.
`resolve` (run a procedure, branch on its outcome) is added with the procedures.
"""

from typing import Any

from pydantic import BaseModel, ValidationError

from tabletop_gm.core.context import Context
from tabletop_gm.effects.base import REGISTRY, EffectResult, Refusal


class TreeRefused(Exception):
    def __init__(self, refusal: Refusal, node: dict[str, Any]) -> None:
        super().__init__(refusal.message)
        self.refusal = refusal
        self.node = node


def run(tree: dict[str, Any], ctx: Context) -> list[EffectResult]:
    """Run every node in order. A refusal raises TreeRefused; the turn's transaction rolls back."""
    if "sequence" in tree:
        results: list[EffectResult] = []
        for node in tree["sequence"]:
            results.extend(run(node, ctx))
        return results
    return [_run_leaf(tree, ctx)]


def _run_leaf(node: dict[str, Any], ctx: Context) -> EffectResult:
    name = node.get("effect")
    handler = REGISTRY.get(name) if isinstance(name, str) else None
    if handler is None:
        raise TreeRefused(Refusal(reason="unknown_effect", message=f"no effect named {name!r}"), node)
    try:
        params: BaseModel = handler.Params.model_validate(node.get("params", {}))
    except ValidationError as error:
        raise TreeRefused(Refusal(reason="bad_params", message=str(error.errors()[0]["msg"])), node) from None
    refusal = handler.validate(ctx, params)
    if refusal is not None:
        raise TreeRefused(refusal, node)
    result = handler.apply(ctx, params)
    ctx.record(f"effect.{handler.name}", result.data)
    return result
