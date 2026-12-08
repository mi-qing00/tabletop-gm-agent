"""Runs an effect tree. Commands and adjudicated rulings end up here.

Design: the interpreter is a `match` over typed node types, so pyright checks
every node type is handled (ADR 0015).
"""

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ValidationError

from tabletop_gm.core.events import Event
from tabletop_gm.core.resolution import EffectResult, Resolution, Verdict
from tabletop_gm.effects.base import EFFECTS, Applied, Refusal
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.tree import NOTHING, Leaf, Node, Resolve, Sequence

RESOLUTION = "resolution"
"""The type of event recorded for each `Resolve` node before its branch
runs: procedure, rolls, verdict, critical, margin and working."""
RESOLUTION_SETTLED = "resolution_settled"
"""The type of event recorded after a `Resolve` node's branch ran: the blow
label, health labels and the ids of the effect events."""
RESOLUTION_ID = "resolution_id"
"""The key both resolution events share: the `resolution` event's id."""
EFFECT_EVENTS = "effect_events"
"""The key, in `resolution_settled`, listing the effect events' ids."""
EFFECT_PREFIX = "effect."
"""Effect events are named this plus the effect's name."""
# The resolution fields known only once the branch has run.
_SETTLED_FIELDS = frozenset({"blow", "effects", "health"})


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
    effect_events: list[str] = field(default_factory=list[str])
    touched: set[str] = field(default_factory=set[str])

    def add(self, other: "_Ran") -> None:
        self.results += other.results
        self.effect_events += other.effect_events
        self.touched |= other.touched


def run(tree: Node, ctx: EffectContext) -> list[EffectResult]:
    """Runs every node of a tree in order.

    Each `Resolve` node records a `resolution` event before its branch and
    a `resolution_settled` event after it; the effects that follow from it
    name the first as their cause. `resolutions_in` joins the two.

    Args:
        tree: A parsed effect tree (see `parse_tree`).
        ctx: The command context; its working state is changed.

    Returns:
        One result per effect that ran, in order.

    Raises:
        TreeRefused: If any effect or procedure refuses. Design: the error
            propagates so the turn's transaction rolls back whole
            (ADR 0005).
    """
    return _run(tree, ctx, None).results


def resolutions_in(ctx: EffectContext) -> list[Resolution]:
    """Returns the record of every resolution recorded so far this turn.

    Each `Resolution` is built from its `resolution` event, its
    `resolution_settled` event and the effect events it lists (ADR 0026).

    Args:
        ctx: The command context.

    Returns:
        The records, in the order their resolutions started.
    """
    return resolutions_from(ctx.events)


def resolutions_from(events: list[Event]) -> list[Resolution]:
    """Returns the record of every resolution in a list of events.

    Args:
        events: Events in the order they were recorded.

    Returns:
        The records, in the order their resolutions started.
    """
    by_id = {event.id: event for event in events}
    settled = {
        str(event.data[RESOLUTION_ID]): event
        for event in events
        if event.type == RESOLUTION_SETTLED
    }
    resolutions: list[Resolution] = []
    for event in events:
        if event.type != RESOLUTION:
            continue
        # Any: event payloads are plain JSON data.
        data: dict[str, Any] = {
            k: v for k, v in event.data.items() if k != RESOLUTION_ID
        }
        after = settled.get(event.id)
        if after is not None:
            data |= {
                k: v for k, v in after.data.items() if k in _SETTLED_FIELDS
            }
            data["effects"] = [
                _effect_result(by_id[i]) for i in after.data[EFFECT_EVENTS]
            ]
        resolutions.append(Resolution.model_validate(data))
    return resolutions


def event_type_of(effect: str) -> str:
    """Returns the type of event an effect records.

    Args:
        effect: The effect's registered name.

    Returns:
        Its own `event` if it names one, else `effect.<name>`.
    """
    own = EFFECTS.get(effect).event if effect in EFFECTS else None
    return own or f"{EFFECT_PREFIX}{effect}"


def effect_named_by(event_type: str) -> str | None:
    """Returns the effect that records events of a type, if any.

    Args:
        event_type: An event's type.

    Returns:
        The effect's name, or None if no effect records this type.
    """
    for name in EFFECTS.names():
        if event_type_of(name) == event_type:
            return name
    return None


def _effect_result(event: Event) -> EffectResult:
    name = effect_named_by(event.type) or event.type
    return EffectResult(effect=name, data=event.data)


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
    event = ctx.record(
        event_type_of(handler.name), applied.result.data, cause
    )
    return _Ran(
        results=[applied.result],
        effect_events=[event.id],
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
    resolution = resolved.resolution
    if resolution is None:
        # Design: a delegating procedure records nothing itself; each
        # resolution it hands back records its own (ADR 0026).
        ran = _Ran()
        for extra in resolved.then:
            ran.add(_run(extra, ctx, cause))
        return ran
    # Design: the log is append-only, so a resolution is two events: what
    # was rolled, recorded before what follows from it, and what that did,
    # recorded after (ADR 0005, ADR 0026).
    resolution_id = ctx.next_event_id
    started = resolution.model_dump(mode="json", exclude=set(_SETTLED_FIELDS))
    event = ctx.record(
        RESOLUTION,
        {RESOLUTION_ID: resolution_id, **started},
        cause,
        rolls=resolution.rolls,
    )
    ran = _Ran()
    for extra in resolved.then:
        ran.add(_run(extra, ctx, event.id))
    ran.add(_run(_branch(node, resolution), ctx, event.id))
    health = ctx.translator.health_changes(before, ctx.state, ran.touched)
    ctx.record(
        RESOLUTION_SETTLED,
        {
            RESOLUTION_ID: resolution_id,
            "blow": resolution.blow,
            "health": {
                k: v.model_dump(mode="json") for k, v in health.items()
            },
            EFFECT_EVENTS: list(ran.effect_events),
        },
        event.id,
    )
    return ran


def _branch(node: Resolve, resolution: Resolution) -> Node:
    if resolution.verdict == Verdict.SUCCESS:
        critical, normal = node.on_critical_success, node.on_success
    else:
        critical, normal = node.on_critical_failure, node.on_failure
    if resolution.critical and critical is not None:
        return critical
    # A procedure that settles the command always has both branches
    # (`branch_problems`); None is only possible for a delegating one.
    return normal if normal is not None else NOTHING


def _swap_in(applied: Applied, ctx: EffectContext) -> None:
    # Design: effects return copies; the interpreter swaps them into the
    # command's working state (ADR 0014).
    for entity in applied.changed:
        ctx.state.replace(entity)
    for module, value in applied.module_data.items():
        ctx.state.replace_module_data(module, value)
