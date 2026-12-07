"""Knowledge's data: facts, disclosed attributes and reveal rules.

Design: knowledge lives on the data it is about; nothing is copied into a
separate store (ADR 0037). It is the module's own data, declared through
its manifest and written flat in entity files (ADR 0038 amendment).
"""

from collections.abc import Mapping
from typing import Annotated, Any, Literal, Self, cast

from pydantic import (
    AfterValidator,
    BaseModel,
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
        known_by: The characters who know it; authors may seed it.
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
    """

    id: str = Field(pattern=_STANDALONE_ID)


class Disclosure(BaseModel):
    """An attribute that can become known, such as a price.

    Knowing it means knowing its current value. Written as the bare rule
    (`price: told`) or in full (`price: {reveal: told, known_by: [...]}`).

    Attributes:
        reveal: How it becomes known.
        known_by: The characters who know it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    reveal: Reveal
    known_by: KnownBy = ()

    @model_validator(mode="before")
    @classmethod
    def _bare_rule(cls, data: Any) -> Any:
        # Any: raw YAML. A word or an `inspect` mapping is the rule alone.
        if isinstance(data, str):
            return {"reveal": data}
        if isinstance(data, dict):
            fields = cast(dict[str, Any], data)
            return {"reveal": fields} if "inspect" in fields else fields
        return data


Disclosures = Annotated[
    Mapping[str, Disclosure],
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


class KnowledgeState(BaseModel):
    """Knowledge's part of the game state.

    Attributes:
        facts: The world's standalone facts.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    facts: tuple[StandaloneFact, ...] = ()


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
