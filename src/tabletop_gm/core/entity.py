"""Every thing in the game is one Entity. Kinds differ by their attributes, not by subclass.

Entities hold data only. All behaviour lives in effects, so each rule exists in one place.
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.ids import EntityRef


class Kind(StrEnum):
    CHARACTER = "character"
    ITEM = "item"
    LOCATION = "location"
    FEATURE = "feature"


class Controller(StrEnum):
    """Who decides what a character does. No hard-coded player: more players = more entities."""

    PLAYER = "player"
    GM = "gm"


class Provenance(StrEnum):
    AUTHORED = "authored"
    GENERATED = "generated"


class Tag(BaseModel):
    """A named effect on an entity, e.g. charmed by the player until turn 14."""

    model_config = ConfigDict(frozen=True)

    name: str
    source: EntityRef | None = None
    until_turn: int | None = None


class Entity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: EntityRef
    kind: Kind
    name: str
    controller: Controller | None = None  # characters only
    attributes: dict[str, int | str | bool] = Field(default_factory=dict[str, int | str | bool])
    tags: list[Tag] = Field(default_factory=list[Tag])
    notes: list[str] = Field(default_factory=list[str])  # read by agents, never by rules
    relations: dict[str, EntityRef] = Field(default_factory=dict[str, EntityRef])
    policies: dict[str, str] = Field(default_factory=dict[str, str])
    provenance: Provenance = Provenance.AUTHORED

    def number(self, attribute: str, default: int = 0) -> int:
        """An integer attribute (hp, str, ac ...). Booleans are not numbers here."""
        value = self.attributes.get(attribute, default)
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{self.id}.{attribute} is not a number: {value!r}")
        return value

    def has_tag(self, name: str) -> bool:
        return any(tag.name == name for tag in self.tags)
