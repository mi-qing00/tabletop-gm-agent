"""The perspective provider: the world from one character (ADR 0040).

Briefings (ADR 0035) and the console's "see as" both need what a character
perceives, knows of elsewhere and knows of itself, and both sit outside the
knowledge module, which only the loader imports (ADR 0038). So the queries
are reached through a registry: the knowledge module registers its
provider when it is loaded, and with none registered a plain-sight
fallback answers from sight alone.

Design: in `ruleset` because `perceive` takes a `Translator`, and every
caller sits above `ruleset` (ADR 0040). The models name things by handles;
the author ids they carry for resolving are excluded from every dump
(ADR 0037).
"""

from collections import Counter
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import Attribute, Entity, EntityType
from tabletop_gm.core.registry import Registry
from tabletop_gm.core.space.distance import NoPosition
from tabletop_gm.core.space.sight import visible_from
from tabletop_gm.core.state import GameState
from tabletop_gm.ruleset.translate import Translator


class KnownFact(BaseModel):
    """A fact a character knows.

    Attributes:
        text: The fact.
        handle: What an agent passes to name it, e.g. `sword.look`.
        ref: Its reference, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    text: str
    handle: str
    ref: str = Field(exclude=True)


class Perceived(BaseModel):
    """Something a character knows is in its location.

    Attributes:
        handle: What the character calls it.
        noun: What it is.
        name: Its name, if known; None while a disclosed name is unknown.
        facts: The facts the character knows about it.
        disclosed: Disclosed attributes the character knows, with their
            current values.
        visible: Whether the character sees it now.
        distance: The distance label, only while visible.
        health: The health label, only while visible.
        attitude: The attitude label, only while visible.
        entity: Its id, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    handle: str
    noun: str | None
    name: str | None
    facts: tuple[KnownFact, ...] = ()
    disclosed: dict[str, Attribute] = Field(
        default_factory=dict[str, Attribute]
    )
    visible: bool
    distance: str | None = None
    health: str | None = None
    attitude: str | None = None
    entity: str = Field(exclude=True)


class ExitView(BaseModel):
    """A way out of the character's location.

    Attributes:
        direction: Its direction, e.g. `east`.
        to: What the character knows of where it leads: its name if
            known, else its noun.
        location: The destination's id, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    direction: str
    to: str | None
    location: str = Field(exclude=True)


class Here(BaseModel):
    """The character's current location, as it knows it.

    Attributes:
        name: Its name if known, else its noun.
        facts: The facts the character knows about it.
        exits: Its exits, by direction.
        location: Its id, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    name: str | None
    facts: tuple[KnownFact, ...] = ()
    exits: tuple[ExitView, ...] = ()
    location: str = Field(exclude=True)


class Perception(BaseModel):
    """What a character knows of where it is (ADR 0037 amendment).

    Attributes:
        here: Its location; None if it is in none.
        entities: What it knows is there, in order of first perception.
    """

    model_config = ConfigDict(frozen=True)

    here: Here | None
    entities: tuple[Perceived, ...] = ()


class Own(BaseModel):
    """One of a character's own facts or disclosed attributes.

    For that character's own briefing only: it includes what is never
    revealed (ADR 0037 amendment).

    Attributes:
        text: The fact, for a fact.
        attribute: The attribute, for a disclosed attribute.
        value: Its current value, for a disclosed attribute.
        reveal: How others may learn it: `sight`, `told`, `inspect`,
            `read` or `never`.
        handle: What the character passes to name it, e.g. `lair`.
        ref: Its reference, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    text: str | None = None
    attribute: str | None = None
    value: Attribute | None = None
    reveal: str
    handle: str
    ref: str = Field(exclude=True)


class Known(BaseModel):
    """A fact or disclosed attribute about something not present.

    Attributes:
        about: What the character calls what it is about, as everywhere
            else: its known name, else its handle or noun; None for a
            standalone fact.
        text: The fact, for a fact.
        attribute: The attribute, for a disclosed attribute.
        value: Its current value, for a disclosed attribute.
        handle: What an agent passes to name it, e.g. `trader.lair`.
        ref: Its reference, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    about: str | None
    text: str | None = None
    attribute: str | None = None
    value: Attribute | None = None
    handle: str
    ref: str = Field(exclude=True)


FACT_SEPARATOR = "."
"""Joins an entity's handle and a fact's id in a fact handle."""


def fact_handle(owner: str | None, part: str) -> str:
    """Returns the handle of a fact or disclosed attribute.

    Design: short and readable, so an agent can name what it tells; the
    actor's own facts need no owner (ADR 0035 amendment).

    Args:
        owner: The handle of what it is about; None for the actor itself
            or for a standalone fact.
        part: The fact's id or the attribute's name.

    Returns:
        `<owner>.<part>`, or `<part>` with no owner.
    """
    return part if owner is None else f"{owner}{FACT_SEPARATOR}{part}"


class PerspectiveProvider(Protocol):
    """What answers the three perspective queries."""

    def perceive(
        self, state: GameState, actor: str, translator: Translator
    ) -> Perception:
        """Returns what a character knows of where it is.

        Args:
            state: The game state.
            actor: The character.
            translator: Its ruleset's labels, for distance and health.

        Returns:
            Its location and what it knows is there.
        """
        ...

    def known_facts(self, state: GameState, actor: str) -> list[Known]:
        """Returns what a character has learned about things not present.

        Args:
            state: The game state.
            actor: The character.

        Returns:
            Facts and disclosed attributes about things elsewhere.
        """
        ...

    def self_knowledge(self, state: GameState, actor: str) -> list[Own]:
        """Returns a character's own facts, secrets included.

        Args:
            state: The game state.
            actor: The character.

        Returns:
            Its facts and disclosed attributes.
        """
        ...


PERSPECTIVES: Registry[PerspectiveProvider] = Registry("perspective provider")
"""At most one provider, registered by a module when it is loaded."""


class SecondProvider(ValueError):
    """A second perspective provider was registered."""


def register_perspective(name: str, provider: PerspectiveProvider) -> None:
    """Registers the perspective provider.

    Args:
        name: The registering module's name.
        provider: The provider.

    Raises:
        SecondProvider: If another provider is already registered; at
            most one may be (ADR 0040).
    """
    taken = PERSPECTIVES.names()
    if taken:
        raise SecondProvider(
            f"perspective provider {name!r} registered while {taken[0]!r} "
            "is; at most one may be"
        )
    PERSPECTIVES.add(name, provider)


def perspective() -> PerspectiveProvider:
    """Returns the registered provider, or plain sight if there is none.

    Returns:
        The provider to ask.
    """
    names = PERSPECTIVES.names()
    return PERSPECTIVES.get(names[0]) if names else PLAIN_SIGHT


def has_provider() -> bool:
    """Whether a module registered a provider; "see as" needs one.

    Returns:
        True if one is registered.
    """
    return bool(PERSPECTIVES.names())


class PlainSight:
    """The fallback with no knowledge module: sight alone.

    What a character sees now, by noun, with distance and health labels;
    no names, no facts, nothing remembered or learned. Handles are nouns,
    numbered from the second of a kind in id order (`goblin`, `goblin_2`).
    """

    def perceive(
        self, state: GameState, actor: str, translator: Translator
    ) -> Perception:
        """Returns what a character sees where it is.

        Args:
            state: The game state.
            actor: The character.
            translator: Its ruleset's labels.

        Returns:
            Its location by noun, its exits, and each visible entity.
        """
        where = state.location_of(actor)
        if where is None:
            return Perception(here=None)
        location = state.get(where)
        here = Here(
            name=_noun(location),
            exits=tuple(
                ExitView(
                    direction=direction,
                    to=_noun(state.get(exit_.to)),
                    location=exit_.to,
                )
                for direction, exit_ in location.exits.items()
            ),
            location=where,
        )
        seen = sorted(visible_from(state, actor))
        handles = _handles([state.get(e) for e in seen])
        return Perception(
            here=here,
            entities=tuple(
                _seen(state, actor, state.get(e), handles[e], translator)
                for e in seen
            ),
        )

    def known_facts(self, state: GameState, actor: str) -> list[Known]:
        """Nothing: plain sight learns no facts.

        Args:
            state: Unused.
            actor: Unused.

        Returns:
            An empty list.
        """
        del state, actor
        return []

    def self_knowledge(self, state: GameState, actor: str) -> list[Own]:
        """Nothing: plain sight has no facts.

        Args:
            state: Unused.
            actor: Unused.

        Returns:
            An empty list.
        """
        del state, actor
        return []


PLAIN_SIGHT = PlainSight()
"""The provider used when no module registered one."""

def _noun(entity: Entity) -> str:
    # An entity with no noun is called by its type: "character", "item".
    return entity.noun or str(entity.type)


def _handles(entities: list[Entity]) -> dict[str, str]:
    counts: Counter[str] = Counter()
    handles: dict[str, str] = {}
    for entity in entities:
        noun = _noun(entity).replace(" ", "_")
        counts[noun] += 1
        n = counts[noun]
        handles[entity.id] = noun if n == 1 else f"{noun}_{n}"
    return handles


def _seen(
    state: GameState,
    actor: str,
    entity: Entity,
    handle: str,
    translator: Translator,
) -> Perceived:
    try:
        distance = translator.distance_label(state, actor, entity.id)
    except NoPosition:
        distance = None
    is_character = entity.type == EntityType.CHARACTER
    return Perceived(
        handle=handle,
        noun=entity.noun,
        name=None,
        visible=True,
        distance=distance,
        health=translator.health(state, entity.id) if is_character else None,
        entity=entity.id,
    )
