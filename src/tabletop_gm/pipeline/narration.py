"""Narration and asides from the narrator: hooks 6 and 7 (ADR 0040).

Design (ADR 0034): two voices speak to the player. The narrator tells the
world in the fiction after an action; in aside mode it answers a question
to the GM out of character. A narrator that fails twice is reported and
replaced by the style file's in-fiction fallback (hook 8), and the steps
already run are kept.
"""

from collections.abc import Sequence
from dataclasses import replace

from tabletop_gm.agents.call import AgentFailed
from tabletop_gm.agents.interpreter import QUESTION
from tabletop_gm.agents.narrator import answer_aside, narrate
from tabletop_gm.agents.styles import load_styles
from tabletop_gm.briefing.sources import Happened, Sources, StepLeft
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import COMMAND
from tabletop_gm.observe.protocol import Error, Narration
from tabletop_gm.pipeline.briefs import sources_for
from tabletop_gm.pipeline.loop import Attempt
from tabletop_gm.pipeline.routes import (
    MessageContext,
    MessageResult,
    route,
    say_aside,
)
from tabletop_gm.pipeline.session import Session
from tabletop_gm.pipeline.transcript import Step
from tabletop_gm.ruleset.commands import ACTOR


def style_of(session: Session) -> str:
    """The session's narration style, or the default.

    Args:
        session: The session.

    Returns:
        A style name.
    """
    return session.style or load_styles().default


def happened_in(attempts: Sequence[Attempt]) -> list[Happened]:
    """This message's commands, as the narrator is told them.

    Args:
        attempts: Every chosen command and its result, in order.

    Returns:
        Each attempt, refused ones with their reason, then any reaction
        the engine ran inside it.
    """
    done: list[Happened] = []
    for attempt in attempts:
        result = attempt.result
        refusal = result.refusal.reason if result.refusal else None
        args = {k: v for k, v in attempt.args.items() if k != ACTOR}
        done.append(
            Happened(attempt.actor, attempt.command, args, refusal, result)
        )
        for reaction in result.reactions:
            for event in reaction.events:
                if event.type != COMMAND:
                    continue
                done.append(
                    Happened(
                        actor=str(event.data["actor"]),
                        command=str(event.data["command"]),
                        args={
                            k: str(v)
                            for k, v in event.data["args"].items()
                            if k != ACTOR
                        },
                        result=reaction,
                    )
                )
    return done


def steps_left(sources: Sources, result: MessageResult) -> list[StepLeft]:
    """The steps that did not run, named as the player names things.

    Args:
        sources: The player's sources, for handles.
        result: The message's result.

    Returns:
        The unmatched step that stopped them, if one did, then each step
        not run, with why they stopped.
    """
    if result.stopped is None:
        return []
    why = result.stopped.reason
    handles = {e: h for h, e in sources.view.handles().items()}

    def left(step: Step) -> StepLeft:
        target = next(iter(step.args.values()), None)
        return StepLeft(
            command=step.command or step.unmatched or "",
            target=handles.get(target, target) if target else None,
            why=why,
        )

    unmatched = [s for s in result.steps if s.unmatched is not None]
    return [left(s) for s in [*unmatched, *result.steps_left]]


def tell(
    ctx: MessageContext,
    before: GameState,
    attempts: Sequence[Attempt],
    result: MessageResult,
) -> None:
    """Narrates an action's message into its result: hook 6.

    Without roles there is no narrator, and no narration.

    Args:
        ctx: The message.
        before: The state before the message, for what was learned.
        attempts: What ran.
        result: The result; its narration is set.
    """
    session = ctx.session
    caller = ctx.caller or session.caller
    if caller is None:
        return
    player = session.player
    sources = sources_for(
        session,
        player,
        happened=happened_in(attempts),
        before=before,
        lines=result.lines,
    )
    sources = replace(sources, steps_left=steps_left(sources, result))
    style = style_of(session)
    styles = load_styles()
    try:
        text = narrate(caller, sources, styles.styles[style], ctx.message_id)
    except AgentFailed as failed:
        session.observer.emit(
            Error(
                code="agent_failed",
                text=f"{failed.role} failed: {failed.reason}",
            )
        )
        text = styles.fallback
    session.observer.emit(Narration(text=text, style=style))
    result.narration = text


@route(QUESTION)
def answer_question(ctx: MessageContext) -> MessageResult:
    """Answers a question to the GM as an aside: hook 7 (ADR 0034).

    Nothing runs: the narrator, in aside mode, answers out of character
    from what the player could know.

    Args:
        ctx: The message.

    Returns:
        The aside.

    Raises:
        AgentFailed: If the narrator failed twice; the message handler
            answers with the fallback (hook 8).
    """
    session = ctx.session
    caller = ctx.caller or session.caller
    if caller is None:
        raise AgentFailed(
            "model_unavailable", "narrator", "none", "the session has no roles"
        )
    question = ctx.interpreted.question or ctx.text
    sources = sources_for(session, session.player, player_words=question)
    text = answer_aside(caller, sources, ctx.message_id)
    return MessageResult(asides=[say_aside(ctx, text, "question")])
