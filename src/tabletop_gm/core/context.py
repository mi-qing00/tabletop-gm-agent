"""Everything an effect needs, passed in as one argument.

Design: effects get state and dice from a TurnContext rather than globals, so
tests build one with fixed dice and a small hand-made state (ADR 0006).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.events import Event, Versions
from tabletop_gm.core.state import GameState


@dataclass
class TurnContext:
    """The working state, dice and event list of one step.

    Attributes:
        state: The working copy inside a transaction.
        dice: The step's only source of randomness.
        versions: Content and prompt versions stamped on every event.
        events: Events recorded so far this step.
    """

    state: GameState
    dice: Dice
    versions: Versions = field(default_factory=Versions)
    events: list[Event] = field(default_factory=list[Event])

    @property
    def step(self) -> int:
        """The number of the step being played (ADR 0030)."""
        return self.state.step

    @property
    def next_event_id(self) -> str:
        """The id the next recorded event will get."""
        return f"s{self.step}.e{len(self.events)}"

    def record(
        self,
        kind: str,
        data: dict[str, object],
        caused_by: str | None = None,
        rolls: Sequence[int] = (),
    ) -> Event:
        """Appends an event to this step's log.

        Design: the log is append-only, so an event is complete when it is
        recorded and never changes afterwards (ADR 0005, ADR 0026).

        Args:
            kind: The event kind, for example "effect.damage".
            data: The event's structured payload.
            caused_by: Id of the event this one follows from, if any.
            rolls: Dice rolled for this event.

        Returns:
            The recorded event.
        """
        event = Event(
            id=self.next_event_id,
            step=self.step,
            kind=kind,
            data=data,
            caused_by=caused_by,
            rolls=list(rolls),
            versions=self.versions,
        )
        self.events.append(event)
        return event
