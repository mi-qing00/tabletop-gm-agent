"""Runs an effect tree. Authored actions and adjudicated rulings end up here.

Design: the interpreter is a `match` over typed node types, so pyright checks
every node kind is handled (ADR 0015).
"""

from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from tabletop_gm.core.outcome import EffectResult, Outcome, Verdict
from tabletop_gm.effects.base import EFFECTS, Applied, Refusal
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.tree import Leaf, Node, Resolve, Sequence

RESOLUTION = "resolution"
"""The kind of event recorded for each `Resolve` node; it holds the
`Outcome`."""


class TreeRefused(Exception):
    """An effect or procedure in the tree refused to run.

    Attributes:
        refusal: Why it refused.
        node: The node that refused.
    """

    def __init__(self, refusal: Refusal, node: Leaf | Resolve) -> None:
        """Creates the error from a refusal and the node that caused it.

        Args:
            refusal: Why the effect or procedure refused.
            node: The node that refused.
        """
        super().__init__(refusal.message)
        self.refusal = refusal
        self.node = node


@dataclass
class _Ran:
    """What running part of a tree produced."""

    results: list[EffectResult] = field(default_factory=list[EffectResult])
    touched: set[str] = field(default_factory=set[str])

    def add(self, other: "_Ran") -> None:
        self.results += other.results
        self.touched |= other.touched


def run(tree: Node, ctx: EffectContext) -> list[EffectResult]:
    """Runs every node of a tree in order.

    Each `Resolve` node records a `resolution` event holding its `Outcome`;
    the effects that follow from it name that event as their cause.

    Args:
        tree: A parsed effect tree (see `parse_tree`).
        ctx: The turn's context; its working state is changed.

    Returns:
        One result per effect that ran, in order.

    Raises:
        TreeRefused: If any effect or procedure refuses. Design: the error
            propagates so the turn's transaction rolls back whole
            (ADR 0005).
    """
    return _run(tree, ctx, None).results


def outcomes_in(ctx: EffectContext) -> list[Outcome]:
    """Returns the outcome of every resolution recorded so far this turn.

    Args:
        ctx: The turn's context.

    Returns:
        The outcomes, in the order their resolutions started.
    """
    return [
        Outcome.model_validate(event.data)
        for event in ctx.events
        if event.kind == RESOLUTION
    ]


def _run(tree: Node, ctx: EffectContext, cause: str | None) -> _Ran:
    match tree:
        case Sequence(steps=steps):
            ran = _Ran()
            for step in steps:
                ran.add(_run(step, ctx, cause))
            return ran
        case Leaf():
            return _run_leaf(tree, ctx, cause)
        case Resolve():
            return _run_resolve(tree, ctx, cause)


def _run_leaf(node: Leaf, ctx: EffectContext, cause: str | None) -> _Ran:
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
    ctx.record(f"effect.{handler.name}", applied.result.data, cause)
    return _Ran(
        results=[applied.result],
        touched={entity.id for entity in applied.changed},
    )


def _run_resolve(node: Resolve, ctx: EffectContext, cause: str | None) -> _Ran:
    if ctx.procedures is None:
        raise TreeRefused(
            Refusal(
                reason="unknown_procedure",
                message="no procedures are available here",
            ),
            node,
        )
    before = ctx.state.model_copy(deep=True)  # shares the frozen entities
    resolved = ctx.procedures.resolve(node.procedure, node.params, ctx)
    if isinstance(resolved, Refusal):
        raise TreeRefused(resolved, node)
    outcome = resolved.outcome
    # Design: the resolution is logged before what follows from it, and
    # completed with effects and health labels once they are known
    # (ADR 0026).
    event = ctx.record(RESOLUTION, {}, cause)
    event.rolls = list(outcome.rolls)
    ran = _Ran()
    for extra in resolved.then:
        ran.add(_run(extra, ctx, event.id))
    ran.add(_run(_branch(node, outcome), ctx, event.id))
    outcome = outcome.model_copy(
        update={
            "effects": tuple(ran.results),
            "health": ctx.translator.health_changes(
                before, ctx.state, ran.touched
            ),
        }
    )
    event.data = outcome.model_dump(mode="json")
    return ran


def _branch(node: Resolve, outcome: Outcome) -> Node:
    if outcome.outcome == Verdict.SUCCESS:
        critical, normal = node.on_critical_success, node.on_success
    else:
        critical, normal = node.on_critical_failure, node.on_failure
    if outcome.critical and critical is not None:
        return critical
    return normal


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
