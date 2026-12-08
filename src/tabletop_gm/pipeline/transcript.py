"""The transcript: what was said and narrated, one entry per message.

Design: the transcript is game memory, kept in the session and saved as
`sessions/<id>/transcript.jsonl`, independent of telemetry; briefings read
it through a view of what one actor witnessed (ADR 0034, ADR 0035
amendment).
"""

from collections.abc import Iterable, Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import LOCATION, EntityType
from tabletop_gm.core.state import GameState
from tabletop_gm.observe.protocol import AsideReason, StopReason

TRANSCRIPT_FILE = "transcript.jsonl"
"""The transcript's file name in a session's folder."""


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Step(_Record):
    """One command a message ran or meant to run.

    Attributes:
        command: The command's name; None for an unmatched step.
        args: Its arguments besides the actor, as author ids.
        refusal: The refusal's reason, if it was refused.
        unmatched: The player's words, for a step no command covers.
        words: What the player's character said, for a step that speaks.
    """

    command: str | None = None
    args: dict[str, str] = Field(default_factory=dict[str, str])
    refusal: str | None = None
    unmatched: str | None = None
    words: str | None = None


class Line(_Record):
    """Words a GM character spoke, to be quoted verbatim.

    Attributes:
        speaker: Who spoke, an entity id.
        words: What they said.
        to: Who they spoke to, if anyone in particular.
    """

    speaker: str
    words: str
    to: str | None = None


class Aside(_Record):
    """The GM speaking outside the fiction.

    Attributes:
        text: What the GM said.
        reason: Why.
    """

    text: str
    reason: AsideReason


class Entry(_Record):
    """One player message and what came of it.

    Attributes:
        message_id: The message's id.
        player: The player character's id.
        text: What the player typed; None for a developer command.
        route: `action`, `question`, `meta` or `clarify`, once chosen.
        steps: The commands run, in order.
        stopped: Why steps stopped early, if they did.
        steps_left: The steps not run.
        lines: What GM characters said, in order.
        asides: What the GM said outside the fiction.
        narration: The narrator's text.
        location: The player's location when the message ended.
        present: Every character that saw it happen: in the player's
            location at the message's start or end.
    """

    message_id: str
    player: str
    text: str | None = None
    route: str | None = None
    steps: list[Step] = Field(default_factory=list[Step])
    stopped: StopReason | None = None
    steps_left: list[Step] = Field(default_factory=list[Step])
    lines: list[Line] = Field(default_factory=list[Line])
    asides: list[Aside] = Field(default_factory=list[Aside])
    narration: str | None = None
    location: str | None = None
    present: list[str] = Field(default_factory=list[str])

    def witnessed_by(self, actor: str) -> bool:
        """Whether an actor saw or heard this entry.

        Args:
            actor: A character's id.

        Returns:
            True if it was present, or words were addressed to it.
        """
        return actor in self.present or any(
            line.to == actor for line in self.lines
        )


def present_at(
    states: Iterable[GameState], player: str
) -> tuple[str | None, list[str]]:
    """Returns where the player ended up and who saw any of it.

    Args:
        states: The states to look at, in order, such as a message's first
            and last.
        player: The player character's id.

    Returns:
        The player's location in the last state, and every character in
        the player's location in any of the states, sorted.
    """
    location: str | None = None
    seen: set[str] = set()
    for state in states:
        location = state.location_of(player)
        if location is None:
            continue
        seen |= {
            e.id
            for e in state.entities.values()
            if e.type == EntityType.CHARACTER
            and e.relations.get(LOCATION) == location
        }
    return location, sorted(seen)


class Transcript:
    """A session's transcript, saved one entry per line as it grows.

    Attributes:
        path: The file it is saved to.
        entries: Every entry, in message order.
    """

    def __init__(self, path: Path, entries: Sequence[Entry] = ()) -> None:
        """Creates the transcript.

        Args:
            path: The file to append entries to.
            entries: Entries already saved.
        """
        self.path = path
        self.entries = list(entries)

    @classmethod
    def load(cls, path: Path) -> "Transcript":
        """Reads a saved transcript.

        Args:
            path: A transcript file; a missing file is an empty transcript.

        Returns:
            The transcript, appending to the same file.
        """
        if not path.exists():
            return cls(path)
        lines = path.read_text(encoding="utf-8").splitlines()
        return cls(path, [Entry.model_validate_json(line) for line in lines])

    def add(self, entry: Entry) -> None:
        """Appends an entry and saves it.

        Args:
            entry: The message's entry.
        """
        self.entries.append(entry)
        with self.path.open("a", encoding="utf-8") as saved:
            saved.write(entry.model_dump_json() + "\n")

    def view(self, actor: str) -> "TranscriptView":
        """Returns what one actor witnessed.

        Args:
            actor: A character's id.

        Returns:
            The actor's view.
        """
        return TranscriptView(self, actor)


class TranscriptView:
    """The entries one actor witnessed (ADR 0035 amendment).

    Attributes:
        transcript: The whole transcript.
        actor: The character whose view this is.
    """

    def __init__(self, transcript: Transcript, actor: str) -> None:
        """Creates the view.

        Args:
            transcript: The whole transcript.
            actor: The character whose view this is.
        """
        self.transcript = transcript
        self.actor = actor

    @property
    def entries(self) -> list[Entry]:
        """The witnessed entries, oldest first."""
        return [
            e for e in self.transcript.entries if e.witnessed_by(self.actor)
        ]

    def last(self, count: int) -> list[Entry]:
        """The most recent witnessed entries.

        Args:
            count: How many at most.

        Returns:
            Up to `count` entries, oldest first.
        """
        return self.entries[-count:] if count > 0 else []
