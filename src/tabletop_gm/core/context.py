"""Everything an effect needs, passed in as one argument instead of reached for as globals.

Tests build a Context with fixed dice and a small hand-made state.
"""

from dataclasses import dataclass, field

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.events import Event, Versions
from tabletop_gm.core.state import GameState


@dataclass
class Context:
    state: GameState  # the working copy inside a transaction
    dice: Dice
    versions: Versions = field(default_factory=Versions)
    events: list[Event] = field(default_factory=list[Event])

    @property
    def turn(self) -> int:
        return self.state.turn

    def record(self, kind: str, data: dict[str, object], caused_by: str | None = None) -> Event:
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
