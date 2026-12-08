"""Handling one player message: hooks 2, 3, 8 and 9 (ADR 0034, ADR 0040).

The fast path or the interpreter picks the route; the route's workflow
runs; the transcript entry is written; `message_done` always follows.
"""

from tabletop_gm.agents.call import AgentFailed
from tabletop_gm.agents.interpreter import Interpreted, interpret
from tabletop_gm.agents.styles import load_styles
from tabletop_gm.core.state import GameState
from tabletop_gm.observe.protocol import (
    Error,
    MessageDone,
    MessageInput,
    MessageStarted,
    Narration,
)
from tabletop_gm.pipeline.briefs import sources_for
from tabletop_gm.pipeline.fast_path import fast_path
from tabletop_gm.pipeline.routes import ROUTES, MessageContext, MessageResult
from tabletop_gm.pipeline.session import Session
from tabletop_gm.pipeline.transcript import Entry, present_at

# Importing the workflows registers the action and meta routes.
from tabletop_gm.pipeline.workflows import step_json


class NoAgents(RuntimeError):
    """A message needed the interpreter, but the session has no roles."""


def choose_route(session: Session, message_id: str, text: str) -> Interpreted:
    """The fast path's reading, else the interpreter's.

    Args:
        session: The session.
        message_id: The message.
        text: What the player typed.

    Returns:
        The route and its steps.

    Raises:
        NoAgents: If the interpreter is needed and the session has none.
        AgentFailed: If the interpreter failed twice.
    """
    sources = sources_for(session, session.player, player_words=text)
    quick = fast_path(sources, text)
    if quick is not None:
        return quick
    if session.caller is None:
        raise NoAgents("the session has no roles to interpret with")
    return interpret(session.caller, sources, message_id)


def style_of(session: Session) -> str:
    """The session's narration style, or the default.

    Args:
        session: The session.

    Returns:
        A style name.
    """
    return session.style or load_styles().default


def _handle(session: Session, message_id: str, text: str) -> MessageResult:
    """Picks the route and runs its workflow: hook 3."""
    interpreted = choose_route(session, message_id, text)
    ctx = MessageContext(
        session=session,
        caller=session.caller,
        message_id=message_id,
        text=text,
        interpreted=interpreted,
    )
    data = {
        "route": interpreted.route,
        "steps": [step_json(s) for s in interpreted.steps],
    }
    with session.observer.run(
        "chain", "workflow", f"{message_id}/workflow", data
    ):
        result = ROUTES.get(interpreted.route)(ctx)
    result.route = interpreted.route
    return result


def handle_message(session: Session, text: str) -> MessageResult:
    """Handles one player message from start to `message_done`.

    Hook 2 (ADR 0040): `message_started`, then one `chain` run around
    everything, then `message_done` with the turn, `player_turn` and
    `stopped`. An agent that fails twice is reported as an `error` frame
    and answered with the in-fiction fallback (hook 8); any other
    exception is reported as `crash`, closes the open runs as errors, and
    goes to the caller after `message_done` (hook 9).

    Args:
        session: The session.
        text: What the player typed.

    Returns:
        What the message did.
    """
    observer = session.observer
    message_id = session.next_message_id()
    observer.emit(
        MessageStarted(
            input=MessageInput(kind="message", text=text),
            message_id=message_id,
        )
    )
    before = session.state
    result = MessageResult()
    try:
        with observer.run("chain", "message", message_id, {"input": text}):
            try:
                result = _handle(session, message_id, text)
            except AgentFailed as failed:
                observer.emit(
                    Error(
                        code="agent_failed",
                        text=f"{failed.role} failed: {failed.reason}",
                    )
                )
                fallback = load_styles().fallback
                observer.emit(Narration(text=fallback, style=style_of(session)))
                result = MessageResult(narration=fallback)
            _write_entry(session, message_id, text, before, result)
    except Exception as crash:
        observer.emit(
            Error(code="crash", text=f"{type(crash).__name__}: {crash}")
        )
        raise
    finally:
        turn = session.engine.whose_turn(session.state)
        observer.emit(
            MessageDone(
                turn=turn.model_dump(mode="json") if turn else None,
                player_turn=result.player_turn,
                stopped=result.stopped,
            )
        )
    return result


def _write_entry(
    session: Session,
    message_id: str,
    text: str,
    before: GameState,
    result: MessageResult,
) -> None:
    location, present = present_at([before, session.state], session.player)
    session.transcript.add(
        Entry(
            message_id=message_id,
            player=session.player,
            text=text,
            route=result.route,
            steps=result.steps,
            stopped=result.stopped.reason if result.stopped else None,
            steps_left=result.steps_left,
            lines=result.lines,
            asides=result.asides,
            narration=result.narration,
            location=location,
            present=present,
        )
    )
