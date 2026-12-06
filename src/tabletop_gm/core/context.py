"""Everything an effect needs, passed in as one argument.

Design: effects get state and dice from a CommandContext rather than globals, so
tests build one with fixed dice and a small hand-made state (ADR 0006).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.events import Event, Versions
from tabletop_gm.core.state import GameState

EVENT_PREFIX = "e"
"""Event ids are this plus a number, one sequence per game (ADR 0030)."""


@dataclass
class CommandContext:
    """The working state, dice and event list of one command.

    Attributes:
        state: The working copy inside a transaction.
        dice: The command's only source of randomness.
        versions: Content and prompt versions stamped on every event.
        events: Events recorded so far in this command.
        command: The command's id, e.g. "c7"; None outside a command.
        actor: Who acts, stamped on every event.
    """

    state: GameState
    dice: Dice
    versions: Versions = field(default_factory=Versions)
    events: list[Event] = field(default_factory=list[Event])
    command: str | None = None
    actor: str | None = None

    @property
    def next_event_id(self) -> str:
        """The id the next recorded event will get."""
        return f"{EVENT_PREFIX}{self.state.events_recorded + 1}"

    def record(
        self,
        type: str,
        data: dict[str, object],
        caused_by: str | None = None,
        rolls: Sequence[int] = (),
    ) -> Event:
        """Appends an event to this command's log.

        Design: the log is append-only, so an event is complete when it is
        recorded and never changes afterwards (ADR 0005, ADR 0026).

        Args:
            type: The event type, for example "effect.damage".
            data: The event's structured payload.
            caused_by: Id of the event this one follows from, if any.
            rolls: Dice rolled for this event.

        Returns:
            The recorded event.
        """
        turns = self.state.turn_order
        event = Event(
            id=self.next_event_id,
            command=self.command,
            actor=self.actor,
            round=turns.round if turns else None,
            turn_of=turns.current if turns else None,
            type=type,
            data=data,
            caused_by=caused_by,
            rolls=list(rolls),
            versions=self.versions,
        )
        self.state.events_recorded += 1
        self.events.append(event)
        return event
