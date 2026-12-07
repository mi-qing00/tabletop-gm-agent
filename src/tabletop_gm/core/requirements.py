"""Requirements: one small language for "is this allowed here?".

Design: exits, NPC facts, commands and policies all ask the same kinds of
question, so requirements are defined once and evaluated by one function
(ADR 0023). Each requirement is a one-key mapping in YAML, for example
`{attribute: {entity: feat.gate, name: open, equals: true}}`.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Annotated, Any, Literal, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    GetJsonSchemaHandler,
    PositiveInt,
    SerializeAsAny,
    StrictBool,
    StrictInt,
    StrictStr,
    Tag,
    model_serializer,
    model_validator,
)
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.registry import Registry

if TYPE_CHECKING:
    # Only for annotations: state imports entity, which imports this module.
    from tabletop_gm.core.state import GameState

ACTOR = "actor"
"""Stands for whoever is acting, wherever a requirement names an entity."""

Subject = Literal["actor"] | EntityRef
"""An entity id, or `actor` for whoever is acting."""

# Strict, so `equals: 1` never matches `true`.
Value = StrictBool | StrictInt | StrictStr


class _Spec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AttributeSpec(_Spec):
    """The body of an `attribute` requirement.

    Attributes:
        entity: Whose attribute.
        name: The attribute's name.
        equals: The value it must have.
    """

    entity: Subject
    name: str
    equals: Value


class ActorHasSpec(_Spec):
    """The body of an `actor_has` requirement.

    Attributes:
        item: The item the actor must carry.
    """

    item: EntityRef


class HasTagSpec(_Spec):
    """The body of a `has_tag` requirement.

    Attributes:
        entity: Who must carry the tag.
        tag: The tag's name.
    """

    entity: Subject
    tag: str


class ActorIsSpec(_Spec):
    """The body of an `actor_is` requirement.

    Attributes:
        entity: The only entity that qualifies.
    """

    entity: EntityRef


class WithinSpec(_Spec):
    """The body of a `within` requirement.

    Attributes:
        of: The entity that must be close to the actor.
        feet: The farthest it may be, in feet; content writes it, such as
            `tell`'s 30 ft earshot.
    """

    of: Subject
    feet: PositiveInt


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


class Within(_Spec):
    """Holds when an entity is in the actor's location, close enough."""

    within: WithinSpec


class AllOf(_Spec):
    """Holds when every part holds."""

    all: list["Requirement"] = Field(min_length=1)


class AnyOf(_Spec):
    """Holds when at least one part holds."""

    any: list["Requirement"] = Field(min_length=1)


class NotRequirement(_Spec):
    """Holds when its part does not."""

    # Serialised as written in YAML: `not`, not `inner`.
    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    inner: "Requirement" = Field(alias="not")


_TYPES = (
    "attribute",
    "actor_has",
    "has_tag",
    "actor_is",
    "within",
    "all",
    "any",
)
_NOT = "not"
_REGISTERED = "registered"
"""The union member that holds every requirement type a module adds."""


class RequirementType(ABC):
    """A requirement type a module adds to the union (ADR 0038).

    Design: the built-in types are a closed union, checked before play
    (ADR 0023). A module adds its own by registering one of these in
    `REQUIREMENT_TYPES`; its YAML looks like any other requirement, a
    mapping with one key.

    Attributes:
        Spec: The model the requirement's body is validated against.
    """

    Spec: type[BaseModel]

    @abstractmethod
    def failure(
        self, spec: BaseModel, state: "GameState", actor: str
    ) -> str | None:
        """Says why the requirement does not hold, if it doesn't.

        Args:
            spec: The validated body, an instance of `Spec`.
            state: The game state; read only.
            actor: Id of whoever is acting.

        Returns:
            A short sentence when it fails; None when it holds.
        """


REQUIREMENT_TYPES: Registry[RequirementType] = Registry("requirement type")
"""Requirement types added by modules, by the key they use in YAML."""


def register_requirement(name: str, requirement: RequirementType) -> None:
    """Adds a requirement type to the union.

    Args:
        name: The key it uses in YAML, e.g. "knows".
        requirement: Its spec model and check.

    Raises:
        ValueError: If the name is built in or already registered.
    """
    if name in (*_TYPES, _NOT, _REGISTERED):
        raise ValueError(f"requirement type {name!r} is built in")
    REQUIREMENT_TYPES.add(name, requirement)


class Registered(_Spec):
    """A requirement of a type a module registered (ADR 0038).

    Written in YAML like the others, `{knows: {...}}`; held as its type
    and its validated body.

    Attributes:
        type: The registered type's name.
        spec: The body, validated by that type's `Spec`.
    """

    # Design: `type`, as for entities (ADR 0030).
    type: str
    spec: SerializeAsAny[BaseModel]

    @model_validator(mode="before")
    @classmethod
    def _from_yaml(cls, data: Any) -> Any:
        # Any: raw YAML, or this model's own fields.
        if not isinstance(data, dict):
            return data
        fields = cast(dict[str, Any], data)
        if len(fields) != 1 or next(iter(fields)) not in REQUIREMENT_TYPES:
            return fields
        [(name, body)] = fields.items()
        spec = REQUIREMENT_TYPES.get(name).Spec.model_validate(body)
        return {"type": name, "spec": spec}

    @model_serializer
    def _to_yaml(self) -> dict[str, Any]:
        # Any: the body is whatever the registered spec dumps.
        return {self.type: self.spec.model_dump(mode="json")}

    @classmethod
    def __get_pydantic_json_schema__(
        cls, core_schema: CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        """Describes the YAML form, which only the registered type knows."""
        # Design: its key is never a built-in one, so a built-in
        # requirement matches exactly one member of the union's `oneOf`.
        return {
            "type": "object",
            "minProperties": 1,
            "maxProperties": 1,
            "propertyNames": {"not": {"enum": sorted((*_TYPES, _NOT))}},
            "description": "A requirement type added by a module.",
        }


def _type_of(data: object) -> str | None:
    """Returns which requirement a value is: its one key, or its model's."""
    if isinstance(data, dict):
        keys = [str(key) for key in cast(dict[object, object], data)]
        if len(keys) != 1:
            return None
        return _REGISTERED if keys[0] in REQUIREMENT_TYPES else keys[0]
    if isinstance(data, Registered):
        return _REGISTERED
    if isinstance(data, NotRequirement):
        return _NOT
    for part in _TYPES:
        if hasattr(data, part):
            return part
    return None


Requirement = Annotated[
    Annotated[AttributeIs, Tag("attribute")]
    | Annotated[ActorHas, Tag("actor_has")]
    | Annotated[HasTag, Tag("has_tag")]
    | Annotated[ActorIs, Tag("actor_is")]
    | Annotated[Within, Tag("within")]
    | Annotated[AllOf, Tag("all")]
    | Annotated[AnyOf, Tag("any")]
    | Annotated[NotRequirement, Tag(_NOT)]
    | Annotated[Registered, Tag(_REGISTERED)],
    Discriminator(_type_of),
]
"""Any requirement. In YAML, a mapping with exactly one key naming its type."""

for _model in (AllOf, AnyOf, NotRequirement):
    _model.model_rebuild()


def type_of(requirement: Requirement) -> str:
    """Returns a requirement's type, as written in YAML.

    Args:
        requirement: Any requirement.

    Returns:
        For example "attribute", "not", or a registered type's name.
    """
    if isinstance(requirement, Registered):
        return requirement.type
    part = _type_of(requirement)
    assert part is not None  # every model has a type
    return part


class Failed(BaseModel):
    """The innermost part of a requirement that did not hold.

    Attributes:
        type: The part's type, e.g. "attribute".
        requirement: The part itself.
        message: A short sentence for logs and the narrator.
    """

    model_config = ConfigDict(frozen=True)

    # Design: `type`, as for entities (ADR 0030).
    type: str
    requirement: Requirement
    message: str


class RequirementResult(BaseModel):
    """Whether a requirement held and, if not, which part failed.

    Attributes:
        holds: Whether the requirement held.
        failed: The innermost failing part; None when it holds.
    """

    model_config = ConfigDict(frozen=True)

    holds: bool
    failed: Failed | None = None


_HOLDS = RequirementResult(holds=True)


def _fail(requirement: Requirement, message: str) -> RequirementResult:
    return RequirementResult(
        holds=False,
        failed=Failed(
            type=type_of(requirement), requirement=requirement, message=message
        ),
    )


def _subject(entity: str, actor: str) -> str:
    return actor if entity == ACTOR else entity


def evaluate(
    requirement: Requirement, state: "GameState", actor: str
) -> RequirementResult:
    """Evaluates a requirement against the state, for one actor.

    Args:
        requirement: The requirement.
        state: The game state; read only.
        actor: Id of whoever is acting, substituted for `actor`.

    Returns:
        Whether it holds and, if not, the innermost failing part: the first
        failing part of `all`, the `any` itself when no part held, and the
        inner part of `not`.

    Raises:
        UnknownEntity: If the requirement names an entity the state lacks.
            The linter checks content for this before play.
    """
    match requirement:
        case AttributeIs(attribute=spec):
            entity = state.get(_subject(spec.entity, actor))
            value = entity.attributes.get(spec.name)
            # Compare types too: in Python, True == 1.
            if type(value) is type(spec.equals) and value == spec.equals:
                return _HOLDS
            return _fail(
                requirement,
                f"{entity.id}.{spec.name} is {value!r}, not {spec.equals!r}",
            )
        case ActorHas(actor_has=spec):
            if spec.item in state.get(actor).inventory:
                return _HOLDS
            return _fail(requirement, f"{actor} does not carry {spec.item}")
        case HasTag(has_tag=spec):
            entity = state.get(_subject(spec.entity, actor))
            if entity.has_tag(spec.tag):
                return _HOLDS
            return _fail(requirement, f"{entity.id} is not {spec.tag}")
        case ActorIs(actor_is=spec):
            if actor == spec.entity:
                return _HOLDS
            return _fail(requirement, f"only {spec.entity} may, not {actor}")
        case Within(within=spec):
            return _within(requirement, spec, state, actor)
        case AllOf(all=parts):
            for part in parts:
                result = evaluate(part, state, actor)
                if not result.holds:
                    return result
            return _HOLDS
        case AnyOf(any=parts):
            if any(evaluate(part, state, actor).holds for part in parts):
                return _HOLDS
            return _fail(requirement, f"none of {len(parts)} options held")
        case NotRequirement(inner=inner):
            if not evaluate(inner, state, actor).holds:
                return _HOLDS
            return _fail(inner, f"{type_of(inner)} holds, but must not")
        case Registered(type=name, spec=spec):
            message = REQUIREMENT_TYPES.get(name).failure(spec, state, actor)
            return _HOLDS if message is None else _fail(requirement, message)


def _within(
    requirement: Requirement, spec: WithinSpec, state: "GameState", actor: str
) -> RequirementResult:
    # Design: imported here, not at the top: space reads the state, whose
    # entities hold requirements (exits), so a top-level import would be
    # circular (ADR 0023, ADR 0037 amendment).
    from tabletop_gm.core.space.distance import NoPosition, distance_between
    from tabletop_gm.core.state import DifferentLocations

    other = _subject(spec.of, actor)
    try:
        feet = distance_between(state, actor, other)
    except (DifferentLocations, NoPosition):
        return _fail(requirement, f"{other} is not here")
    if feet > spec.feet:
        return _fail(
            requirement, f"{other} is {feet} ft away, beyond {spec.feet} ft"
        )
    return _HOLDS


@dataclass
class Names:
    """Everything a requirement refers to by name, for the linter.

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


def parts(requirement: Requirement) -> Iterator[Requirement]:
    """Yields a requirement and every part nested in it, depth first.

    Args:
        requirement: Any requirement.

    Yields:
        The requirement itself, then its parts.
    """
    yield requirement
    match requirement:
        case AllOf(all=inner) | AnyOf(any=inner):
            for part in inner:
                yield from parts(part)
        case NotRequirement(inner=inner):
            yield from parts(inner)
        case _:
            pass


def names_in(requirement: Requirement) -> Names:
    """Collects the entities, items and tags a requirement names.

    Args:
        requirement: Any requirement.

    Returns:
        The names, excluding `actor`.
    """
    names = Names()
    for part in parts(requirement):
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
            case Within(within=spec):
                names.entities.add(spec.of)
            case _:
                pass
    names.entities.discard(ACTOR)
    return names
