"""Plays scripted messages through a session as hook 2 will (ADR 0040).

A stand-in for `handle_message` until it exists (M3 T14): the same frames,
in the same order, around the turn loop.
"""

from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.engine import COMMAND, CommandResult
from tabletop_gm.observe.protocol import (
    MessageDone,
    MessageInput,
    MessageStarted,
)
from tabletop_gm.pipeline.loop import CONTINUES, run
from tabletop_gm.pipeline.session import Session
from tabletop_gm.pipeline.transcript import Entry, Step, present_at
from tests.stub_agent import gm_controllers


class Says:
    """A player whose message is the given choices."""

    decided_by = None

    def __init__(self, *choices: CommandChoice) -> None:
        self.choices = list(choices)
        self.given: list[CommandChoice] = []

    def choose(self, state, actor):
        if not self.choices:
            return None
        self.given.append(self.choices.pop(0))
        return self.given[-1]


def _players(results: list[CommandResult], player: str):
    """The results of the player's own choices, in order."""
    for r in results:
        if r.decided_by is not None:
            continue
        done = next((e for e in r.events if e.type == COMMAND), None)
        if r.refusal is not None or (done and done.data["actor"] == player):
            yield r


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
    before = session.state
    says = Says(*choices)
    try:
        with observer.run("chain", "message", message, {"input": text}):
            controllers = {
                **gm_controllers(session.state, session.engine.ruleset),
                session.player: says,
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
            location, present = present_at(
                [before, session.state], session.player
            )
            mine = list(_players(ran.results, session.player))
            session.transcript.add(
                Entry(
                    message_id=message,
                    player=session.player,
                    text=text,
                    steps=[
                        Step(
                            command=c.command,
                            args=dict(c.args),
                            refusal=r.refusal.reason if r.refusal else None,
                        )
                        for c, r in zip(says.given, mine, strict=True)
                    ],
                    location=location,
                    present=present,
                )
            )
    finally:
        turn = session.engine.whose_turn(session.state)
        observer.emit(
            MessageDone(
                turn=turn.model_dump(mode="json") if turn else None,
                player_turn=player_turn,
            )
        )
    return message
