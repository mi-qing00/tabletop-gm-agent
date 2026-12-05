"""Every thing in the game is one Entity.

Design: kinds differ by their attributes, not by subclass, and entities hold
data only. All behaviour lives in effects, so each rule exists in one place
(ADR 0009).
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.ids import EntityRef

Attribute = int | str | bool


class Kind(StrEnum):
    """What sort of thing an entity is."""

    CHARACTER = "character"
    ITEM = "item"
    LOCATION = "location"
    FEATURE = "feature"


class Controller(StrEnum):
    """Who decides what a character does.

    There is no hard-coded player: more players means more entities.
    """

    PLAYER = "player"
    GM = "gm"


class Provenance(StrEnum):
    """Whether an entity was written by an author or generated in play."""

    AUTHORED = "authored"
    GENERATED = "generated"


class Tag(BaseModel):
    """A named effect on an entity, e.g. charmed by the player until turn 14.

    Attributes:
        name: The tag's name, defined in the ruleset's tags.yaml.
        source: The entity that caused it, if any.
        until_turn: The last turn it lasts, if limited.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    source: EntityRef | None = None
    until_turn: int | None = None


class Entity(BaseModel):
    """A character, item, location or feature.

    Attributes:
        id: Unique id such as "npc.odo".
        kind: What sort of thing it is.
        name: The name shown to players.
        controller: Who controls it; characters only.
        attributes: Numbers and labels such as hp, str and attitude.
        tags: Named effects on it.
        notes: Free text read by agents, never by rules.
        relations: Named links to other entities, such as location.
        policies: Per-entity policy overrides.
        provenance: Authored or generated.
    """

    model_config = ConfigDict(extra="forbid")

    id: EntityRef
    kind: Kind
    name: str
    controller: Controller | None = None
    attributes: dict[str, Attribute] = Field(
        default_factory=dict[str, Attribute]
    )
    tags: list[Tag] = Field(default_factory=list[Tag])
    notes: list[str] = Field(default_factory=list[str])
    relations: dict[str, EntityRef] = Field(
        default_factory=dict[str, EntityRef]
    )
    policies: dict[str, str] = Field(default_factory=dict[str, str])
    provenance: Provenance = Provenance.AUTHORED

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
