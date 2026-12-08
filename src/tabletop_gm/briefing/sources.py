"""What a briefing is rendered from (ADR 0035 and its amendments).

Design: the three perspective queries are asked once per briefing,
through the registered provider or the plain-sight fallback, and every
block reads the result (ADR 0040). Transcript entries are read through
`Witnessed`, the fields a briefing needs, because the transcript lives in
the pipeline, above this layer.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from tabletop_gm.core.state import GameState
from tabletop_gm.engine import CommandResult
from tabletop_gm.ruleset.content import Ruleset
from tabletop_gm.ruleset.perspective import (
    Known,
    Own,
    Perception,
    perspective,
)
from tabletop_gm.ruleset.translate import Translator


@dataclass(frozen=True)
class Perspective:
    """One actor's view of the world at one moment.

    Attributes:
        actor: The character, an entity id; never rendered.
        perception: What it knows of where it is.
        known: What it has learned about things not present.
        own: Its own facts and disclosed attributes, secrets included.
    """

    actor: str
    perception: Perception
    known: list[Known]
    own: list[Own]


def perspective_of(
    state: GameState, actor: str, translator: Translator
) -> Perspective:
    """Asks the perspective provider about one actor.

    Args:
        state: The state.
        actor: The character.
        translator: Its ruleset's labels.

    Returns:
        The actor's perspective.
    """
    provider = perspective()
    return Perspective(
        actor=actor,
        perception=provider.perceive(state, actor, translator),
        known=provider.known_facts(state, actor),
        own=provider.self_knowledge(state, actor),
    )


class SpokenLine(Protocol):
    """A transcript line, as a briefing reads it."""

    @property
    def speaker(self) -> str:
        """Who spoke, an entity id."""
        ...

    @property
    def words(self) -> str:
        """What they said."""
        ...


class Witnessed(Protocol):
    """A transcript entry the actor witnessed, as a briefing reads it."""

    @property
    def message_id(self) -> str:
        """The message's id."""
        ...

    @property
    def text(self) -> str | None:
        """What the player typed."""
        ...

    @property
    def lines(self) -> Sequence[SpokenLine]:
        """What GM characters said."""
        ...

    @property
    def narration(self) -> str | None:
        """The narrator's text."""
        ...


@dataclass(frozen=True)
class StepLeft:
    """A step of the message that did not run, and why.

    Attributes:
        command: The command's name.
        target: The handle it named, if any.
        why: `refused`, `stopped_short`, `mode_changed` or `unmatched`.
    """

    command: str
    target: str | None
    why: str


@dataclass(frozen=True)
class Sources:
    """Everything a briefing block may read, for one actor and call.

    Attributes:
        state: The state now.
        ruleset: The ruleset, for commands and label sets.
        translator: Its labels.
        view: The actor's perspective.
        player_words: The player's message, for the interpreter.
        recent: Transcript entries the actor witnessed, oldest first.
        persona: The actor's persona card, for roleplay (T11).
        results: What this message's engine calls returned, in order.
        before: The state before this message, for what changed.
        steps_left: Steps that did not run, and why.
        speaker_handles: The actor's handle for each speaker it knows,
            for quoting lines without author ids.
    """

    state: GameState
    ruleset: Ruleset
    translator: Translator
    view: Perspective
    player_words: str | None = None
    recent: Sequence[Witnessed] = ()
    persona: str | None = None
    results: Sequence[CommandResult] = ()
    before: GameState | None = None
    steps_left: Sequence[StepLeft] = ()
    speaker_handles: dict[str, str] = field(default_factory=dict[str, str])

    @property
    def actor(self) -> str:
        """The actor's entity id; never rendered."""
        return self.view.actor
