"""Knowledge's data: facts, disclosed attributes and reveal rules.

Design: knowledge lives on the data it is about; nothing is copied into a
separate store (ADR 0037). It is the module's own data, declared through
its manifest and written flat in entity files (ADR 0038 amendment).
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, Literal, Self, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    model_validator,
)

from tabletop_gm.core.entity import Entity, freeze
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.state import GameState

NAME = "knowledge"
"""The module's name, and the key of its data."""

SIGHT = "sight"
TOLD = "told"
READ = "read"
NEVER = "never"
RevealName = Literal["sight", "told", "read", "never"]
"""The reveal rules written as a bare word."""


class Inspect(BaseModel):
    """What an `inspect` check needs to reveal a fact.

    Attributes:
        skill: The skill the check uses.
        difficulty: A label of the ruleset's `difficulty` set; the number
            behind it stays in the ruleset (ADR 0001).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    skill: str
    difficulty: str


class InspectRule(BaseModel):
    """The reveal rule `{inspect: {skill, difficulty}}`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    inspect: Inspect


Reveal = RevealName | InspectRule
"""How a fact or disclosed attribute becomes known (ADR 0037)."""

KnownBy = tuple[EntityRef, ...]
"""The characters who know a fact or disclosed attribute."""

_LOCAL_ID = r"^[a-z0-9_]+$"
_STANDALONE_ID = r"^[a-z0-9_]+(\.[a-z0-9_]+)*$"


class Fact(BaseModel):
    """A descriptive truth on an entity.

    Attributes:
        id: Local to the entity: `look`. Its reference is
            `<entity id>.<fact id>`, so each template copy's facts have
            their own references with nothing rewritten.
        text: The truth itself, as narration may use it.
        reveal: How it becomes known.
        known_by: Other characters who know it; authors may seed it. The
            entity it is on always knows it (ADR 0037 amendment).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=_LOCAL_ID)
    text: str
    reveal: Reveal
    known_by: KnownBy = ()


class StandaloneFact(Fact):
    """A fact on no entity, a clue, from a world's facts/ folder.

    Attributes:
        id: Its reference, which no entity or other fact may have.
        source: The file it was loaded from, for lint messages; never
            serialised, so a snapshot does not carry it.
    """

    id: str = Field(pattern=_STANDALONE_ID)
    source: Path | None = Field(default=None, exclude=True)


NAME_FIELD = "name"
"""The one entity field that may be disclosed besides its attributes: until
it is known, an entity is referred to by its noun (ADR 0037 amendment)."""


class Disclosure(BaseModel):
    """An attribute that can become known, such as a price, or the name.

    Knowing it means knowing its current value. Written as the bare rule
    (`price: told`) or in full (`price: {reveal: told, known_by: [...]}`).

    Attributes:
        reveal: How it becomes known.
        known_by: The characters who know it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    reveal: Reveal
    known_by: KnownBy = ()


def _bare_rule(data: Any) -> Any:
    # Any: raw YAML. A word or an `inspect` mapping is the rule alone.
    if isinstance(data, str):
        return {"reveal": data}
    if isinstance(data, dict):
        fields = cast(dict[str, Any], data)
        return {"reveal": fields} if "inspect" in fields else fields
    return data


# Design: the schema shows both spellings, so editors accept `price: told`.
DisclosureEntry = Annotated[
    Disclosure,
    BeforeValidator(_bare_rule, json_schema_input_type=Reveal | Disclosure),
]

Disclosures = Annotated[
    Mapping[str, DisclosureEntry],
    AfterValidator(freeze),
    PlainSerializer(dict, return_type=dict[str, Disclosure]),
]


def _no_disclosures() -> Mapping[str, Disclosure]:
    return freeze({})


class KnowledgeFields(BaseModel):
    """Knowledge's fields on an entity, written flat in its file.

    Attributes:
        facts: Its facts.
        disclose: Attribute name to how its value becomes known.
            Mechanics such as hp are never disclosed (ADR 0037).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    facts: tuple[Fact, ...] = ()
    disclose: Disclosures = Field(default_factory=_no_disclosures)

    @model_validator(mode="after")
    def _ids_unique(self) -> Self:
        seen: set[str] = set()
        for fact in self.facts:
            if fact.id in seen:
                raise ValueError(f"fact id '{fact.id}' is used twice")
            seen.add(fact.id)
        return self


def _freeze_handles(
    handles: Mapping[str, Mapping[str, str]],
) -> Mapping[str, Mapping[str, str]]:
    return freeze({viewer: freeze(own) for viewer, own in handles.items()})


def _dump_handles(
    handles: Mapping[str, Mapping[str, str]],
) -> dict[str, dict[str, str]]:
    return {viewer: dict(own) for viewer, own in handles.items()}


Handles = Annotated[
    Mapping[str, Mapping[str, str]],
    AfterValidator(_freeze_handles),
    PlainSerializer(_dump_handles, return_type=dict[str, dict[str, str]]),
]
"""Character to (entity to handle), each in order of first perception."""


def _no_handles() -> Mapping[str, Mapping[str, str]]:
    return freeze({})


class KnowledgeState(BaseModel):
    """Knowledge's part of the game state.

    Attributes:
        facts: The world's standalone facts.
        handles: How each character refers to what it has perceived;
            assigned once and never changed (ADR 0037).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    facts: tuple[StandaloneFact, ...] = ()
    handles: Handles = Field(default_factory=_no_handles)

    def handles_of(self, viewer: str) -> Mapping[str, str]:
        """Returns one character's handles.

        Args:
            viewer: The character.

        Returns:
            Entity id to handle, in order of first perception.
        """
        return self.handles.get(viewer, freeze({}))

    def with_handle(self, viewer: str, entity: str, handle: str) -> Self:
        """Returns a copy where a character has one more handle.

        Args:
            viewer: The character.
            entity: What it perceived.
            handle: What it calls it.

        Returns:
            The changed copy; this state is unchanged.
        """
        own = {**self.handles_of(viewer), entity: handle}
        handles = _freeze_handles({**self.handles, viewer: own})
        return self.model_copy(update={"handles": handles})


def knowledge_of(entity: Entity) -> KnowledgeFields:
    """Returns an entity's facts and disclosed attributes.

    Args:
        entity: Any entity.

    Returns:
        Its knowledge fields; empty if it has none.
    """
    return entity.data_of(NAME, KnowledgeFields)


def fact_ref(entity_id: str, fact_id: str) -> str:
    """Returns the reference of an entity's fact or disclosed attribute.

    Args:
        entity_id: The entity, e.g. `npc.odo`.
        fact_id: The fact's local id or the attribute's name.

    Returns:
        For example `npc.odo.look`.
    """
    return f"{entity_id}.{fact_id}"


def entity_fact_refs(entity: Entity) -> dict[str, Fact]:
    """Returns an entity's facts by reference.

    Args:
        entity: Any entity.

    Returns:
        Reference to fact, in the entity's order.
    """
    return {
        fact_ref(entity.id, fact.id): fact
        for fact in knowledge_of(entity).facts
    }


def facts_by_ref(state: GameState) -> dict[str, Fact]:
    """Returns every fact in the game, on entities and standalone.

    Args:
        state: The game state.

    Returns:
        Reference to fact: entities' facts in entity order, then the
        standalone facts.
    """
    found: dict[str, Fact] = {}
    for entity in state.entities.values():
        found.update(entity_fact_refs(entity))
    for fact in state.data_of(NAME, KnowledgeState).facts:
        found[fact.id] = fact
    return found


KnowledgeRule = Fact | Disclosure
"""A fact or a disclosed attribute: what a reference names."""


def rules_by_ref(
    state: GameState,
) -> dict[str, tuple[str | None, KnowledgeRule]]:
    """Returns every fact and disclosed attribute, with the entity it is on.

    Args:
        state: The game state.

    Returns:
        Reference to (the entity's id, or None if standalone; the fact or
        disclosure).
    """
    found: dict[str, tuple[str | None, KnowledgeRule]] = {}
    for entity in state.entities.values():
        fields = knowledge_of(entity)
        for fact in fields.facts:
            found[fact_ref(entity.id, fact.id)] = (entity.id, fact)
        for attribute, disclosure in fields.disclose.items():
            found[fact_ref(entity.id, attribute)] = (entity.id, disclosure)
    for fact in state.data_of(NAME, KnowledgeState).facts:
        found[fact.id] = (None, fact)
    return found


def knows_rule(actor: str, owner: str | None, rule: KnowledgeRule) -> bool:
    """Returns whether a character knows one fact or disclosed attribute.

    Args:
        actor: The character.
        owner: The entity the rule is on; None for a standalone fact.
        rule: The fact or disclosure.

    Returns:
        True if the actor is the entity it is on, or is in `known_by`.
    """
    return actor == owner or actor in rule.known_by


def knowledge_state(state: GameState) -> KnowledgeState:
    """Returns knowledge's part of the game state.

    Args:
        state: The game state.

    Returns:
        Its standalone facts and handles.
    """
    return state.data_of(NAME, KnowledgeState)


def next_handle(state: GameState, viewer: str, entity: Entity) -> str:
    """Returns the handle a character gives an entity it first perceives.

    The noun, numbered when repeated: numbered from 1 when the state holds
    another entity with the same noun, so two goblins are `goblin_1` and
    `goblin_2` in order of first perception, and a lone trader is
    `trader` (ADR 0037). A later arrival with a noun already used
    continues the numbering.

    Args:
        state: The game state.
        viewer: The character.
        entity: What it perceives; it has a noun.

    Returns:
        The handle.
    """
    noun = entity.noun or entity.type.value
    held = knowledge_state(state).handles_of(viewer)
    same = [e for e in held if state.get(e).noun == noun]
    others = [
        e
        for e in state.entities.values()
        if e.noun == noun and e.id not in (entity.id, viewer)
    ]
    if not same and not others:
        return noun
    return f"{noun}_{len(same) + 1}"
