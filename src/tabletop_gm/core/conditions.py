"""Conditions: one small language for "is this allowed here?".

Design: exits, NPC facts, actions and policies all ask the same kinds of
question, so conditions are defined once and evaluated by one function
(ADR 0023). Each condition is a one-key mapping in YAML, for example
`{attribute: {entity: feat.gate, name: open, equals: true}}`.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Annotated, Literal, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    Tag,
)

from tabletop_gm.core.ids import EntityRef

if TYPE_CHECKING:
    # Only for annotations: state imports entity, which imports this module.
    from tabletop_gm.core.state import GameState

ACTOR = "actor"
"""Stands for whoever is acting, wherever a condition names an entity."""

Subject = Literal["actor"] | EntityRef
"""An entity id, or `actor` for whoever is acting."""

# Strict, so `equals: 1` never matches `true`.
Value = StrictBool | StrictInt | StrictStr


class _Spec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AttributeSpec(_Spec):
    """The body of an `attribute` condition.

    Attributes:
        entity: Whose attribute.
        name: The attribute's name.
        equals: The value it must have.
    """

    entity: Subject
    name: str
    equals: Value


class ActorHasSpec(_Spec):
    """The body of an `actor_has` condition.

    Attributes:
        item: The item the actor must carry.
    """

    item: EntityRef


class HasTagSpec(_Spec):
    """The body of a `has_tag` condition.

    Attributes:
        entity: Who must carry the tag.
        tag: The tag's name.
    """

    entity: Subject
    tag: str


class ActorIsSpec(_Spec):
    """The body of an `actor_is` condition.

    Attributes:
        entity: The only entity that qualifies.
    """

    entity: EntityRef


class AttributeIs(_Spec):
    """Holds when an entity's attribute has a value."""

    attribute: AttributeSpec


class ActorHas(_Spec):
    """Holds when the actor carries an item."""

    actor_has: ActorHasSpec


class HasTag(_Spec):
    """Holds when an entity carries a tag."""

    has_tag: HasTagSpec


class ActorIs(_Spec):
    """Holds only for one entity."""

    actor_is: ActorIsSpec


class AllOf(_Spec):
    """Holds when every part holds."""

    all: list["Condition"] = Field(min_length=1)


class AnyOf(_Spec):
    """Holds when at least one part holds."""

    any: list["Condition"] = Field(min_length=1)


class NotCondition(_Spec):
    """Holds when its part does not."""

    # Serialised as written in YAML: `not`, not `inner`.
    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    inner: "Condition" = Field(alias="not")


_KINDS = ("attribute", "actor_has", "has_tag", "actor_is", "all", "any")
_NOT = "not"


def _kind_of(data: object) -> str | None:
    """Returns which condition a value is: its one key, or its model's."""
    if isinstance(data, dict):
        keys = [str(key) for key in cast(dict[object, object], data)]
        return keys[0] if len(keys) == 1 else None
    if isinstance(data, NotCondition):
        return _NOT
    for kind in _KINDS:
        if hasattr(data, kind):
            return kind
    return None


Condition = Annotated[
    Annotated[AttributeIs, Tag("attribute")]
    | Annotated[ActorHas, Tag("actor_has")]
    | Annotated[HasTag, Tag("has_tag")]
    | Annotated[ActorIs, Tag("actor_is")]
    | Annotated[AllOf, Tag("all")]
    | Annotated[AnyOf, Tag("any")]
    | Annotated[NotCondition, Tag(_NOT)],
    Discriminator(_kind_of),
]
"""Any condition. In YAML, a mapping with exactly one key naming its kind."""

for _model in (AllOf, AnyOf, NotCondition):
    _model.model_rebuild()


def kind_of(condition: Condition) -> str:
    """Returns a condition's kind, as written in YAML.

    Args:
        condition: Any condition.

    Returns:
        For example "attribute" or "not".
    """
    kind = _kind_of(condition)
    assert kind is not None  # every model has a kind
    return kind


class Failed(BaseModel):
    """The innermost part of a condition that did not hold.

    Attributes:
        kind: The part's kind, e.g. "attribute".
        condition: The part itself.
        message: A short sentence for logs and the narrator.
    """

    model_config = ConfigDict(frozen=True)

    kind: str
    condition: Condition
    message: str


class ConditionResult(BaseModel):
    """Whether a condition held and, if not, which part failed.

    Attributes:
        holds: Whether the condition held.
        failed: The innermost failing part; None when it holds.
    """

    model_config = ConfigDict(frozen=True)

    holds: bool
    failed: Failed | None = None


_HOLDS = ConditionResult(holds=True)


def _fail(condition: Condition, message: str) -> ConditionResult:
    return ConditionResult(
        holds=False,
        failed=Failed(
            kind=kind_of(condition), condition=condition, message=message
        ),
    )


def _subject(entity: str, actor: str) -> str:
    return actor if entity == ACTOR else entity


def evaluate(
    condition: Condition, state: "GameState", actor: str
) -> ConditionResult:
    """Evaluates a condition against the state, for one actor.

    Args:
        condition: The condition.
        state: The game state; read only.
        actor: Id of whoever is acting, substituted for `actor`.

    Returns:
        Whether it holds and, if not, the innermost failing part: the first
        failing part of `all`, the `any` itself when no part held, and the
        inner part of `not`.

    Raises:
        UnknownEntity: If the condition names an entity the state lacks.
            The linter checks content for this before play.
    """
    match condition:
        case AttributeIs(attribute=spec):
            entity = state.get(_subject(spec.entity, actor))
            value = entity.attributes.get(spec.name)
            # Compare types too: in Python, True == 1.
            if type(value) is type(spec.equals) and value == spec.equals:
                return _HOLDS
            return _fail(
                condition,
                f"{entity.id}.{spec.name} is {value!r}, not {spec.equals!r}",
            )
        case ActorHas(actor_has=spec):
            if spec.item in state.get(actor).inventory:
                return _HOLDS
            return _fail(condition, f"{actor} does not carry {spec.item}")
        case HasTag(has_tag=spec):
            entity = state.get(_subject(spec.entity, actor))
            if entity.has_tag(spec.tag):
                return _HOLDS
            return _fail(condition, f"{entity.id} is not {spec.tag}")
        case ActorIs(actor_is=spec):
            if actor == spec.entity:
                return _HOLDS
            return _fail(condition, f"only {spec.entity} may, not {actor}")
        case AllOf(all=parts):
            for part in parts:
                result = evaluate(part, state, actor)
                if not result.holds:
                    return result
            return _HOLDS
        case AnyOf(any=parts):
            if any(evaluate(part, state, actor).holds for part in parts):
                return _HOLDS
            return _fail(condition, f"none of {len(parts)} options held")
        case NotCondition(inner=inner):
            if not evaluate(inner, state, actor).holds:
                return _HOLDS
            return _fail(inner, f"{kind_of(inner)} holds, but must not")


@dataclass
class Names:
    """Everything a condition refers to by name, for the linter.

    Attributes:
        entities: Entity ids (not `actor`).
        items: Item ids the actor must carry.
        tags: Tag names.
        attributes: (entity, attribute) pairs, excluding the actor's.
    """

    entities: set[str] = field(default_factory=set[str])
    items: set[str] = field(default_factory=set[str])
    tags: set[str] = field(default_factory=set[str])
    attributes: set[tuple[str, str]] = field(
        default_factory=set[tuple[str, str]]
    )


def parts(condition: Condition) -> Iterator[Condition]:
    """Yields a condition and every part nested in it, depth first.

    Args:
        condition: Any condition.

    Yields:
        The condition itself, then its parts.
    """
    yield condition
    match condition:
        case AllOf(all=inner) | AnyOf(any=inner):
            for part in inner:
                yield from parts(part)
        case NotCondition(inner=inner):
            yield from parts(inner)
        case _:
            pass


def names_in(condition: Condition) -> Names:
    """Collects the entities, items and tags a condition names.

    Args:
        condition: Any condition.

    Returns:
        The names, excluding `actor`.
    """
    names = Names()
    for part in parts(condition):
        match part:
            case AttributeIs(attribute=spec):
                names.entities.add(spec.entity)
                if spec.entity != ACTOR:
                    names.attributes.add((spec.entity, spec.name))
            case ActorHas(actor_has=spec):
                names.items.add(spec.item)
            case HasTag(has_tag=spec):
                names.entities.add(spec.entity)
                names.tags.add(spec.tag)
            case ActorIs(actor_is=spec):
                names.entities.add(spec.entity)
            case _:
                pass
    names.entities.discard(ACTOR)
    return names
