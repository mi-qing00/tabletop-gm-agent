"""One transaction per turn: effects change a working copy; the turn commits or rolls back whole.

A crash or a refused step halfway through a turn can never leave half-applied state.
"""

from dataclasses import dataclass

from tabletop_gm.core.context import Context
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.events import Event, Versions
from tabletop_gm.core.state import GameState


@dataclass(frozen=True)
class Committed:
    state: GameState
    events: list[Event]
    rolls: list[int]


class TurnTransaction:
    def __init__(self, state: GameState, dice: Dice, versions: Versions | None = None) -> None:
        self._original = state
        working = state.model_copy(deep=True)
        working.turn = state.turn + 1
        self.context = Context(state=working, dice=dice, versions=versions or Versions())
        self._closed = False

    def commit(self) -> Committed:
        self._ensure_open()
        self._closed = True
        return Committed(
            state=self.context.state, events=list(self.context.events), rolls=list(self.context.dice.rolled)
        )

    def rollback(self) -> GameState:
        """Discard everything; the state before the turn is returned untouched."""
        self._ensure_open()
        self._closed = True
        return self._original

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("this turn's transaction is already closed")
