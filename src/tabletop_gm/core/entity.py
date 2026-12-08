"""Every thing in the game is one Entity.

Design: types differ by their attributes, not by subclass, and entities hold
data only. All behaviour lives in effects, so each rule exists in one place
(ADR 0009).
"""

import builtins
from collections.abc import Mapping
from enum import StrEnum
from functools import partial
from types import MappingProxyType
from typing import Annotated, Any, Literal, Never, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    model_validator,
)

from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.module_data import (
    ENTITY_FIELDS,
    ModuleValues,
    data_of,
    dump_module_data,
    frozen_module_data,
    parse_module_data,
)
from tabletop_gm.core.requirements import Requirement
from tabletop_gm.core.space.geometry import (
    NORTH,
    Blocks,
    Cover,
    Facing,
    Point,
    Rect,
    Size,
    footprint,
)
from tabletop_gm.core.space.layout import Placement

Attribute = int | str | bool

LOCATION = "location"
"""The relation naming the location an entity is in."""
DEFEATED = "defeated"
"""The tag of an entity at 0 hp: it cannot act (ADR 0021)."""
WIELDING = "wielding"
"""The relation naming the item a character fights with (ADR 0021)."""
PARENT = "parent"
"""The relation naming the location that contains a location (ADR 0031)."""

PolicyValue = Literal["forbid", "allow", "allow_with_consequences"]
"""What a policy allows: refuse, allow, or allow but with consequences."""


def freeze[K, V](mapping: Mapping[K, V]) -> Mapping[K, V]:
    """Returns a read-only copy of a mapping.

    Args:
        mapping: Any mapping.

    Returns:
        A read-only view of a private copy, so the original can't change it.
    """
    return MappingProxyType(dict(mapping))


# Shared by every entity without attributes, relations or policies.
_EMPTY: Mapping[str, Never] = MappingProxyType({})


def _no_entries() -> Mapping[str, Never]:
    # A factory, because Pydantic deep-copies plain defaults.
    return _EMPTY


# Design: entity collections are read-only so state changes only through
# effects that return copies (ADR 0014). Serialised as plain dicts.
Attributes = Annotated[
    Mapping[str, Attribute],
    AfterValidator(freeze),
    PlainSerializer(dict, return_type=dict[str, Attribute]),
]
Relations = Annotated[
    Mapping[str, EntityRef],
    AfterValidator(freeze),
    PlainSerializer(dict, return_type=dict[str, str]),
]
Policies = Annotated[
    Mapping[str, PolicyValue],
    AfterValidator(freeze),
    PlainSerializer(dict, return_type=dict[str, PolicyValue]),
]


# Design: one read-only slot of module data, keyed by module name; core
# never knows what is inside (ADR 0038 amendment).
EntityModuleData = Annotated[
    ModuleValues,
    BeforeValidator(partial(parse_module_data, ENTITY_FIELDS)),
    AfterValidator(frozen_module_data),
    PlainSerializer(dump_module_data, return_type=dict[str, Any]),
]


def _no_module_data() -> ModuleValues:
    return frozen_module_data({})


class Trigger(StrEnum):
    """What makes a GM character react (ADR 0033).

    The other triggers in ADR 0033 (`item_taken`, `named`) come later.
    """

    ADDRESSED = "addressed"
    HARMFUL_IN_VIEW = "harmful_in_view"


JOIN_COMBAT = "join_combat"
"""The response that makes a character take part in the fight (ADR 0024)."""
AGENT = "agent"
"""The response that gives a character a reaction turn its controller
decides (ADR 0033)."""

ReactsTo = Annotated[
    Mapping[Trigger, str],
    AfterValidator(freeze),
    PlainSerializer(dict, return_type=dict[str, str]),
]
"""Trigger to response: a command name, `join_combat` or `agent`."""


def _no_reactions() -> Mapping[Trigger, str]:
    return freeze({})


class Exit(BaseModel):
    """A way out of a location.

    Design: exits are objects with a shared requirement, so a closed gate or a
    locked door is content only (ADR 0023).

    Attributes:
        to: The location it leads to.
        requires: What must hold for someone to pass; None if always open.
        blocked_by: The entity in the way when `requires` fails, if any.
        at: In a location with a size, the square on its edge where the
            exit is (ADR 0028).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    to: EntityRef
    requires: Requirement | None = None
    blocked_by: EntityRef | None = None
    at: Point | None = None


Exits = Annotated[
    Mapping[str, Exit],
    AfterValidator(freeze),
    PlainSerializer(dict, return_type=dict[str, Exit]),
]


class EntityType(StrEnum):
    """What sort of thing an entity is."""

    CHARACTER = "character"
    ITEM = "item"
    LOCATION = "location"
    FEATURE = "feature"


class Controller(StrEnum):
    """The controller names the engine itself knows (ADR 0032).

    A character's `controller` is any name: `player`, or the name of a
    behaviour or agent the pipeline answers with. There is no hard-coded
    player: more players means more entities.
    """

    PLAYER = "player"
    GM_AGENT = "gm_agent"
    """A GM character a model plays; it needs a persona card (M3)."""


class Provenance(StrEnum):
    """Whether an entity was written by an author or generated in play."""

    AUTHORED = "authored"
    GENERATED = "generated"


class Tag(BaseModel):
    """A named effect on an entity, e.g. charmed by the player until round 3.

    Attributes:
        name: The tag's name, defined in the ruleset's tags.yaml.
        source: The entity that caused it, if any.
        until_round: The last round of the current combat it lasts, if
            limited; it ends when that round or the combat ends (ADR 0024).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    source: EntityRef | None = None
    until_round: int | None = None


class Overrides(BaseModel):
    """What a placement changes in its template's copy (ADR 0031).

    Design: the same shape as an entity file, so an author writes an
    override as they would the field itself. Each field given replaces the
    template's; the mappings in `MERGED_OVERRIDES` merge key by key.

    Attributes:
        name: The copy's name.
        noun: What it is called before its name is known.
        controller: What answers for it.
        attributes: Attributes to set; the others are kept.
        tags: Its tags.
        notes: Its notes.
        relations: Relations to set; the others are kept.
        proficiencies: Its proficiencies.
        menu: The commands it may use.
        reacts_to: Its reactions.
        policies: Policies to set; the others are kept.
        blocks: What it blocks, for features.
        cover: The cover it gives, for features.
        blocks_while: When it blocks, for features.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str | None = None
    noun: str | None = None
    controller: str | None = None
    attributes: Attributes | None = None
    tags: tuple[Tag, ...] | None = None
    notes: tuple[str, ...] | None = None
    relations: Relations | None = None
    proficiencies: tuple[str, ...] | None = None
    menu: tuple[str, ...] | None = None
    reacts_to: ReactsTo | None = None
    policies: Policies | None = None
    blocks: Blocks | None = None
    cover: Cover | None = None
    blocks_while: Requirement | None = None


MERGED_OVERRIDES = frozenset({"attributes", "relations", "policies"})
"""Overrides merged into the template's mapping instead of replacing it."""

Placement.model_rebuild(_types_namespace={"Overrides": Overrides})


class Entity(BaseModel):
    """A character, item, location or feature.

    Attributes:
        id: Unique id such as "npc.odo".
        type: What sort of thing it is.
        name: The name shown to players.
        noun: What it is called before its name is known, such as
            "trader"; a core field, since every entity needs one whatever
            modules a ruleset lists (ADR 0037, ADR 0038 amendment).
        controller: What answers for it, characters only: `player`, or a
            behaviour or agent the pipeline knows by name (ADR 0032).
        attributes: Numbers and labels such as hp, str and attitude.
        tags: Named effects on it.
        notes: Free text read by agents, never by rules.
        persona: For characters: the persona card's path, relative to the
            world folder, e.g. `personas/odo.md` (M3 plan, T11).
        relations: Named links to other entities, such as location.
        inventory: Ids of the items a character carries (ADR 0022).
        exits: For locations: ways out, by direction (ADR 0023).
        proficiencies: For characters: skills they are proficient in.
        menu: For GM characters: the only commands they may use; one
            without a menu may use none (ADR 0033).
        reacts_to: For GM characters: trigger to response (ADR 0033).
        policies: Per-entity policy overrides.
        provenance: Authored or generated.
        position: Where it is now: the north-west corner of its square, or
            of its footprint, in feet. Set from a layout when the world
            loads; not for locations (ADR 0031).
        size: For locations: the box in feet that holds things on a grid;
            outside it is wall. For features: the footprint when facing
            north. Others occupy one square.
        facing: For features with a size: which way they were placed.
        layout: For locations with a size: their starting placements.
        blocks: For features: whether they stop movement or sight.
        cover: For features: the cover they give to someone behind them.
        blocks_while: For features: they block only while this holds,
            e.g. a door while it is closed.
        module_data: The fields modules declare, by module name; written
            flat in YAML and routed here by the loader (ADR 0038
            amendment). Read and changed through `data_of` and
            `with_module_data`.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: EntityRef
    # Design: `type`, not `kind`, though it shadows a builtin: one word
    # for what an object is (ADR 0030).
    type: EntityType
    name: str
    noun: str | None = None
    controller: str | None = None
    attributes: Attributes = Field(default_factory=_no_entries)
    tags: tuple[Tag, ...] = ()
    notes: tuple[str, ...] = ()
    persona: str | None = None
    relations: Relations = Field(default_factory=_no_entries)
    inventory: tuple[EntityRef, ...] = ()
    exits: Exits = Field(default_factory=_no_entries)
    proficiencies: tuple[str, ...] = ()
    menu: tuple[str, ...] | None = None
    reacts_to: ReactsTo = Field(default_factory=_no_reactions)
    policies: Policies = Field(default_factory=_no_entries)
    provenance: Provenance = Provenance.AUTHORED
    position: Point | None = None
    size: Size | None = None
    facing: Facing = NORTH
    layout: tuple[Placement, ...] = ()
    blocks: Blocks | None = None
    cover: Cover | None = None
    blocks_while: Requirement | None = None
    module_data: EntityModuleData = Field(default_factory=_no_module_data)

    @model_validator(mode="after")
    def _geometry_fits_type(self) -> Self:
        if self.type == EntityType.LOCATION and self.position is not None:
            raise ValueError("a location has a size, not a position")
        if self.type != EntityType.LOCATION and self.layout:
            raise ValueError("only locations have a layout")
        if self.type != EntityType.CHARACTER and self.persona is not None:
            raise ValueError("only characters have a persona")
        if self.layout and self.size is None:
            raise ValueError("a location with a layout needs a size")
        if self.type in (EntityType.CHARACTER, EntityType.ITEM) and (
            self.size is not None
        ):
            raise ValueError("characters and items occupy one square")
        feature_only = {
            "blocks": self.blocks,
            "cover": self.cover,
            "blocks_while": self.blocks_while,
        }
        if self.type != EntityType.FEATURE:
            for name, value in feature_only.items():
                if value is not None:
                    raise ValueError(f"only features have `{name}`")
        return self

    @property
    def footprint(self) -> Rect | None:
        """The rectangle a placed feature with a size covers, if any."""
        if self.type != EntityType.FEATURE:
            return None
        if self.position is None or self.size is None:
            return None
        return footprint(self.position, self.size, self.facing)

    def __deepcopy__(self, memo: dict[int, Any] | None = None) -> Self:
        """Returns this entity itself.

        Design: an immutable entity can be shared, so copying a state shares
        its entities instead of copying them (ADR 0014).

        Args:
            memo: Unused; part of the deepcopy protocol.

        Returns:
            This entity.
        """
        return self

    def overridden(self, overrides: Overrides) -> "Entity":
        """Returns a copy with a placement's overrides applied (ADR 0031).

        Args:
            overrides: The fields to replace or, for mappings, merge.

        Returns:
            The validated copy.

        Raises:
            pydantic.ValidationError: If the result is not a valid entity,
                e.g. `cover` given to a character.
        """
        fields = self.model_dump()
        for key, value in overrides.model_dump(exclude_unset=True).items():
            fields[key] = (
                {**fields[key], **value} if key in MERGED_OVERRIDES else value
            )
        return Entity.model_validate(fields)

    def with_attributes(self, **changes: Attribute) -> Self:
        """Returns a copy with some attributes set.

        Args:
            **changes: Attributes to set or replace.

        Returns:
            The changed copy; this entity is unchanged.
        """
        merged = freeze({**self.attributes, **changes})
        return self.model_copy(update={"attributes": merged})

    def with_relations(self, **changes: str | None) -> Self:
        """Returns a copy with some relations set or removed.

        Args:
            **changes: Relations to set; a value of None removes it.

        Returns:
            The changed copy; this entity is unchanged.
        """
        merged = {**self.relations, **changes}
        kept = {name: to for name, to in merged.items() if to is not None}
        return self.model_copy(update={"relations": freeze(kept)})

    def with_inventory(self, *items: str) -> Self:
        """Returns a copy whose inventory is exactly `items`.

        Args:
            *items: Item ids, in order.

        Returns:
            The changed copy; this entity is unchanged.
        """
        return self.model_copy(update={"inventory": tuple(items)})

    def with_tags(self, *tags: Tag) -> Self:
        """Returns a copy whose tags are exactly `tags`.

        Args:
            *tags: The new tags, in order.

        Returns:
            The changed copy; this entity is unchanged.
        """
        return self.model_copy(update={"tags": tuple(tags)})

    # builtins.type: the `type` field shadows the builtin in this class.
    def data_of[M: BaseModel](
        self, module: str, model: builtins.type[M]
    ) -> M:
        """Returns one module's fields on this entity.

        Args:
            module: The module's name.
            model: The module's entity-fields model.

        Returns:
            The stored fields, or the model's defaults if none are stored.

        Raises:
            TypeError: If the stored fields are not of `model`.
        """
        return data_of(self.module_data, module, model)

    def with_module_data(self, module: str, value: BaseModel) -> Self:
        """Returns a copy with one module's fields replaced.

        Args:
            module: The module's name.
            value: Its new fields, an instance of its entity-fields model.

        Returns:
            The changed copy; this entity is unchanged.
        """
        merged = frozen_module_data({**self.module_data, module: value})
        return self.model_copy(update={"module_data": merged})

    def number(self, attribute: str, default: int = 0) -> int:
        """Returns an integer attribute such as hp, str or ac.

        Args:
            attribute: The attribute's name.
            default: Value to use if the attribute is absent.

        Returns:
            The attribute's value.

        Raises:
            TypeError: If the value is not an integer. Booleans are not
                numbers here.
        """
        value = self.attributes.get(attribute, default)
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{self.id}.{attribute} is not a number: {value!r}")
        return value

    def has_tag(self, name: str) -> bool:
        """Returns whether the entity carries a tag with this name.

        Args:
            name: The tag name.

        Returns:
            True if any of its tags has this name.
        """
        return any(tag.name == name for tag in self.tags)
