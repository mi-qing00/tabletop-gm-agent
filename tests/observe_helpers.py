"""Plays scripted messages through a session as hook 2 will (ADR 0040).

A stand-in for `handle_message` until it exists (M3 T14): the same frames,
in the same order, around the turn loop.
"""

from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.observe.protocol import (
    MessageDone,
    MessageInput,
    MessageStarted,
)
from tabletop_gm.pipeline.loop import CONTINUES, run
from tabletop_gm.pipeline.session import Session
from tests.stub_agent import gm_controllers


class Says:
    """A player whose message is the given choices."""

    decided_by = None

    def __init__(self, *choices: CommandChoice) -> None:
        self.choices = list(choices)

    def choose(self, state, actor):
        return self.choices.pop(0) if self.choices else None


def play_message(session: Session, text: str, *choices: CommandChoice) -> str:
    """Plays one message of commands; returns its id."""
    message = session.next_message_id()
    observer = session.observer
    observer.emit(
        MessageStarted(
            input=MessageInput(kind="message", text=text), message_id=message
        )
    )
    player_turn = CONTINUES
    try:
        with observer.run("chain", "message", message, {"input": text}):
            controllers = {
                **gm_controllers(session.state, session.engine.ruleset),
                session.player: Says(*choices),
            }
            ran = run(
                session.engine,
                session.state,
                controllers,
                session.dice,
                message=message,
                observer=observer,
                grids=session.grids,
            )
            session.record(ran.results)
            player_turn = ran.player_turn
    finally:
        turn = session.engine.whose_turn(session.state)
        observer.emit(
            MessageDone(
                turn=turn.model_dump(mode="json") if turn else None,
                player_turn=player_turn,
            )
        )
    return message
