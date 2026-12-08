"""Routes: one registered workflow per kind of message (ADR 0034).

The interpreter's reply, or the fast path's, names a route; the message
handler looks up its workflow here and runs it. Adding a route is adding
a workflow, not changing the handler.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from tabletop_gm.agents.call import Caller
from tabletop_gm.agents.interpreter import CLARIFY, Interpreted, ResolvedStep
from tabletop_gm.core.registry import Registry
from tabletop_gm.effects.base import Refusal
from tabletop_gm.observe.protocol import AsideReason, GmAside, Stopped
from tabletop_gm.pipeline.loop import CONTINUES, PlayerTurn
from tabletop_gm.pipeline.session import Session
from tabletop_gm.pipeline.transcript import Aside, Line, Step

NOT_SUPPORTED_YET = "not_supported_yet"
"""Refusal reason: a step no command covers; the adjudicator is M3b."""


@dataclass
class MessageContext:
    """What a workflow works with, for one message.

    Attributes:
        session: The session.
        caller: The session's role caller; None if it has no roles.
        message_id: The message's id.
        text: What the player typed.
        interpreted: The route and its steps.
    """

    session: Session
    caller: Caller | None
    message_id: str
    text: str
    interpreted: Interpreted


@dataclass
class MessageResult:
    """What a workflow did, for `message_done` and the transcript.

    Attributes:
        route: The route that handled the message.
        player_turn: `new` if the player's turn moved on, else `continues`.
        stopped: Why steps stopped early, if they did.
        steps: The steps run, refused ones included.
        steps_left: The steps not run.
        lines: What GM characters said.
        asides: What the GM said outside the fiction.
        narration: The narrator's text.
    """

    route: str | None = None
    player_turn: PlayerTurn = CONTINUES
    stopped: Stopped | None = None
    steps: list[Step] = field(default_factory=list[Step])
    steps_left: list[Step] = field(default_factory=list[Step])
    lines: list[Line] = field(default_factory=list[Line])
    asides: list[Aside] = field(default_factory=list[Aside])
    narration: str | None = None


Workflow = Callable[[MessageContext], MessageResult]
"""Handles one message on its route."""

ROUTES: Registry[Workflow] = Registry("route")
"""Every route's workflow, by route name."""


def route(name: str) -> Callable[[Workflow], Workflow]:
    """Registers a workflow for a route.

    Args:
        name: The route.

    Returns:
        A decorator that registers the workflow and returns it.
    """

    def register(workflow: Workflow) -> Workflow:
        ROUTES.add(name, workflow)
        return workflow

    return register


def say_aside(ctx: MessageContext, text: str, reason: AsideReason) -> Aside:
    """Speaks outside the fiction: hook 7 (ADR 0040).

    Args:
        ctx: The message.
        text: What the GM says.
        reason: `clarify`, `question`, `meta` or `unreadable`.

    Returns:
        The aside, for the transcript.
    """
    aside = Aside(text=text, reason=reason)
    ctx.session.observer.emit(GmAside(text=aside.text, reason=aside.reason))
    return aside


def unmatched_refusal(step: ResolvedStep) -> Refusal:
    """Refuses a step no command covers, until the adjudicator (M3b).

    Args:
        step: An unmatched step.

    Returns:
        A `not_supported_yet` refusal naming the player's words.
    """
    return Refusal(
        reason=NOT_SUPPORTED_YET,
        message=f"nothing covers '{step.unmatched}' yet",
    )


@route(CLARIFY)
def clarify(ctx: MessageContext) -> MessageResult:
    """Asks the player one question back; nothing runs (ADR 0034).

    Args:
        ctx: The message.

    Returns:
        The aside, and nothing else.
    """
    question = ctx.interpreted.question or ""
    return MessageResult(asides=[say_aside(ctx, question, "clarify")])
