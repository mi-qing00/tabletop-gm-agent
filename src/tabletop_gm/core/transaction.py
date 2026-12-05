"""One transaction per step (ADR 0005, ADR 0030).

Design: effects change a working copy and the step commits or rolls back
whole, so a crash or a refused step can never leave half-applied state
(ADR 0005).
"""

from dataclasses import dataclass

from tabletop_gm.core.context import TurnContext
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.events import Event, Versions
from tabletop_gm.core.state import GameState


@dataclass(frozen=True)
class Committed:
    """The result of a committed step.

    Attributes:
        state: The state after the step.
        events: Events recorded during the step.
        rolls: Every die rolled during the step, for replay.
    """

    state: GameState
    events: list[Event]
    rolls: list[int]


class TurnTransaction:
    """Holds a step's working state until it is committed or rolled back."""

    def __init__(
        self,
        state: GameState,
        dice: Dice,
        versions: Versions | None = None,
    ) -> None:
        """Starts a step on a copy of `state`.

        Args:
            state: The state before the step. It is never changed.
            dice: The dice for this step.
            versions: Versions to stamp on this step's events.
        """
        self._original = state
        # Entities are frozen, so the deep copy shares them (ADR 0014).
        working = state.model_copy(deep=True)
        working.step = state.step + 1
        self.context = TurnContext(
            state=working, dice=dice, versions=versions or Versions()
        )
        self._closed = False

    def commit(self) -> Committed:
        """Ends the step, keeping its changes.

        Returns:
            The new state, the step's events and its rolls.

        Raises:
            RuntimeError: If the transaction is already closed.
        """
        self._ensure_open()
        self._closed = True
        return Committed(
            state=self.context.state,
            events=list(self.context.events),
            rolls=list(self.context.dice.rolled),
        )

    def rollback(self) -> GameState:
        """Ends the step, discarding everything.

        Returns:
            The state before the step, untouched.

        Raises:
            RuntimeError: If the transaction is already closed.
        """
        self._ensure_open()
        self._closed = True
        return self._original

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("this step's transaction is already closed")
