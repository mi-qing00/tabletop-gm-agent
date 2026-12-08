"""What a briefing is rendered from (ADR 0035 and its amendments).

Design: the three perspective queries are asked once per briefing,
through the registered provider or the plain-sight fallback, and every
block reads the result (ADR 0040). Transcript entries are read through
`Witnessed`, the fields a briefing needs, because the transcript lives in
the pipeline, above this layer.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from tabletop_gm.core.state import GameState
from tabletop_gm.effects.base import Refusal
from tabletop_gm.engine import CommandResult, TurnView
from tabletop_gm.ruleset.content import Ruleset
from tabletop_gm.ruleset.perspective import (
    Known,
    Own,
    Perception,
    fact_handle,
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

    def refs(self) -> set[str]:
        """Every fact and disclosed attribute the actor knows, by ref.

        For code that resolves, never for rendering: refs are author ids.

        Returns:
            The refs, `<entity id>.<fact or attribute>`.
        """
        found = {k.ref for k in self.known} | {o.ref for o in self.own}
        here = self.perception.here
        if here is not None:
            found |= {f.ref for f in here.facts}
        for seen in self.perception.entities:
            found |= {f.ref for f in seen.facts}
            found |= {f"{seen.entity}.{a}" for a in seen.disclosed}
        return found

    def handles(self) -> dict[str, str]:
        """Every handle the actor has for something where it is.

        Returns:
            Handle to entity id, for what it perceives here, visible or
            remembered.
        """
        return {p.handle: p.entity for p in self.perception.entities}

    def places(self) -> dict[str, str]:
        """How the actor names its place and where its exits lead.

        Returns:
            Name to location id.
        """
        here = self.perception.here
        if here is None:
            return {}
        found = {e.to: e.location for e in here.exits if e.to}
        if here.name:
            found[here.name] = here.location
        return found

    def fact_handles(self) -> dict[str, str]:
        """Every fact handle a briefing shows the actor, to its ref.

        Returns:
            Handle to ref, e.g. `sword.price` to `item.sword.price`.
        """
        found = {k.handle: k.ref for k in self.known}
        found |= {o.handle: o.ref for o in self.own}
        here = self.perception.here
        if here is not None:
            found |= {f.handle: f.ref for f in here.facts}
        for seen in self.perception.entities:
            found |= {f.handle: f.ref for f in seen.facts}
            found |= {
                fact_handle(seen.handle, a): f"{seen.entity}.{a}"
                for a in seen.disclosed
            }
        return found

    def knows(self, ref: str) -> bool:
        """Whether the actor knows a fact or disclosed attribute.

        Args:
            ref: The reference, e.g. `item.sword.price`.

        Returns:
            True if it is among what the actor perceives or knows.
        """
        return ref in self.refs()


UNKNOWN_HANDLE = "unknown_handle"
"""Refusal reason: a handle the actor has for nothing here."""
UNKNOWN_FACT = "unknown_fact"
"""Refusal reason: a fact handle the actor was never shown."""


def resolve_handle(view: Perspective, handle: str) -> str | Refusal:
    """Maps a handle an agent passed back to the entity it names.

    Args:
        view: The actor's perspective.
        handle: The handle, e.g. `goblin_2`.

    Returns:
        The entity's id, or an `unknown_handle` refusal.
    """
    found = view.handles().get(handle)
    if found is None:
        return Refusal(
            reason=UNKNOWN_HANDLE, message=f"nothing here is called '{handle}'"
        )
    return found


def resolve_fact_handle(view: Perspective, handle: str) -> str | Refusal:
    """Maps a fact handle an agent passed back to its ref.

    Design: agents name facts by handle, never by ref; one the teller does
    not know resolves to nothing (ADR 0035 amendment, ADR 0037).

    Args:
        view: The teller's perspective.
        handle: The handle, e.g. `sword.price`.

    Returns:
        The ref, e.g. `item.sword.price`, or an `unknown_fact` refusal.
    """
    ref = view.fact_handles().get(handle)
    if ref is None:
        return Refusal(
            reason=UNKNOWN_FACT, message=f"you know nothing called '{handle}'"
        )
    return ref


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
class Happened:
    """One command of this message, as the narrator is told it.

    Attributes:
        actor: Who acted.
        command: The command's name.
        args: Its arguments besides the actor, as author ids; rendered
            as handles.
        refusal: The refusal's reason, if it was refused.
        result: The engine's result, for resolutions and changes.
    """

    actor: str
    command: str
    args: dict[str, str]
    refusal: str | None = None
    result: CommandResult | None = None


@dataclass(frozen=True)
class Sources:
    """Everything a briefing block may read, for one actor and call.

    Attributes:
        state: The state now.
        ruleset: The ruleset, for commands and label sets.
        translator: Its labels.
        view: The actor's perspective.
        player_words: The player's message, for the interpreter; for
            roleplay, the words the player's character said to it.
        recent: Transcript entries the actor witnessed, oldest first.
        persona: The actor's persona card, section to text, for roleplay.
        turn: Whose turn it is and what is left, as `TurnView`.
        happened: This message's commands, in order.
        before_view: The actor's perspective before this message, for
            what it learned.
        lines: What GM characters said this message, verbatim.
        steps_left: Steps that did not run, and why.
        labels: The choice label sets the role may choose from.
        budget: The budget of the block being rendered, in tokens; set
            by the block, for blocks that fit themselves to it.
    """

    state: GameState
    ruleset: Ruleset
    translator: Translator
    view: Perspective
    player_words: str | None = None
    recent: Sequence[Witnessed] = ()
    persona: Mapping[str, str] | None = None
    turn: TurnView | None = None
    happened: Sequence[Happened] = ()
    before_view: Perspective | None = None
    lines: Sequence[SpokenLine] = ()
    steps_left: Sequence[StepLeft] = ()
    labels: Sequence[str] = ()
    budget: int | None = None

    @property
    def actor(self) -> str:
        """The actor's entity id; never rendered."""
        return self.view.actor
