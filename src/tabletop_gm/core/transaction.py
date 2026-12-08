"""One transaction per command (ADR 0005, ADR 0030).

Design: effects change a working copy and the command commits or rolls back
whole, so a crash or a refused command can never leave half-applied state
(ADR 0005).
"""

from dataclasses import dataclass

from tabletop_gm.core.context import CommandContext
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.events import Event, Versions
from tabletop_gm.core.state import GameState


@dataclass(frozen=True)
class Committed:
    """The result of a committed command.

    Attributes:
        state: The state after the command.
        events: Events recorded during the command.
        rolls: Every die rolled during the command, for replay.
    """

    state: GameState
    events: list[Event]
    rolls: list[int]


COMMAND_PREFIX = "c"
"""Command ids are this plus a number, one sequence per game (ADR 0030)."""


class CommandTransaction:
    """Holds a command's working state until it is committed or rolled back.

    Also used for engine bookkeeping that is not a command, such as ending a
    creature's turn; its events then have no command id.
    """

    def __init__(
        self,
        state: GameState,
        dice: Dice,
        versions: Versions | None = None,
        *,
        actor: str | None = None,
        is_command: bool = True,
        message: str | None = None,
    ) -> None:
        """Starts a command on a copy of `state`.

        Args:
            state: The state before the command. It is never changed.
            dice: The dice for this command.
            versions: Versions to stamp on this command's events.
            actor: Who acts, stamped on every event.
            is_command: Whether this runs a command and so gets the next
                command id; False for bookkeeping such as ending a turn.
            message: The player message being handled, stamped on every
                event; None outside a message (ADR 0040).
        """
        self._original = state
        # Entities are frozen, so the deep copy shares them (ADR 0014).
        working = state.model_copy(deep=True)
        command = None
        if is_command:
            # A rollback discards the working copy, so a refused command's
            # id is used again by the next one.
            working.commands_executed += 1
            command = f"{COMMAND_PREFIX}{working.commands_executed}"
        self.context = CommandContext(
            state=working,
            dice=dice,
            versions=versions or Versions(),
            command=command,
            actor=actor,
            message=message,
        )
        self._closed = False

    def commit(self) -> Committed:
        """Ends the command, keeping its changes.

        Returns:
            The new state, the command's events and its rolls.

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
        """Ends the command, discarding everything.

        Returns:
            The state before the command, untouched.

        Raises:
            RuntimeError: If the transaction is already closed.
        """
        self._ensure_open()
        self._closed = True
        return self._original

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("this command's transaction is already closed")
