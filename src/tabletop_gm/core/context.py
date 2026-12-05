"""Everything an effect needs, passed in as one argument.

Design: effects get state and dice from a Context rather than globals, so
tests build one with fixed dice and a small hand-made state (ADR 0006).
"""

from dataclasses import dataclass, field

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.events import Event, Versions
from tabletop_gm.core.state import GameState


@dataclass
class Context:
    """The working state, dice and event list of one turn.

    Attributes:
        state: The working copy inside a transaction.
        dice: The turn's only source of randomness.
        versions: Content and prompt versions stamped on every event.
        events: Events recorded so far this turn.
    """

    state: GameState
    dice: Dice
    versions: Versions = field(default_factory=Versions)
    events: list[Event] = field(default_factory=list[Event])

    @property
    def turn(self) -> int:
        """The number of the turn being played."""
        return self.state.turn

    def record(
        self,
        kind: str,
        data: dict[str, object],
        caused_by: str | None = None,
    ) -> Event:
        """Appends an event to this turn's log.

        Args:
            kind: The event kind, for example "effect.damage".
            data: The event's structured payload.
            caused_by: Id of the event this one follows from, if any.

        Returns:
            The recorded event.
        """
        event = Event(
            id=f"t{self.turn}.e{len(self.events)}",
            turn=self.turn,
            kind=kind,
            data=data,
            caused_by=caused_by,
            versions=self.versions,
        )
        self.events.append(event)
        return event
