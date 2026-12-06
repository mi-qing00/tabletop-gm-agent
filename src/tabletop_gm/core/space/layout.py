"""Layouts: where things start in a location (ADR 0031).

Design: a location lists its starting placements, each a copy of a reusable
template or a unique entity from its own file, like stamps in a map editor.
Loading a world turns them into entities with positions; the game state
then holds the live positions and nothing writes back to the layout.
"""

from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.space.geometry import NORTH, Facing, Point, Size

Override = int | str | bool | list[str]
"""A value a placement may override: an attribute, `name` or `notes`."""


class Placement(BaseModel):
    """One entry of a location's layout.

    Attributes:
        template: A template to copy, e.g. "tpl.goblin".
        entity: A unique entity, defined in its own file, to place.
        at: The north-west corner of the placed footprint, after rotation.
        facing: Which way it faces; east and west swap width and depth.
        size: For features: the footprint when facing north, replacing the
            template's (walls).
        id: The copy's id; minted from the template's name if None.
        overrides: For copies: `name`, `notes`, or attributes to set.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    template: EntityRef | None = None
    entity: EntityRef | None = None
    at: Point
    facing: Facing = NORTH
    size: Size | None = None
    id: EntityRef | None = None
    overrides: dict[str, Override] = {}

    @model_validator(mode="after")
    def _template_or_entity(self) -> Self:
        if (self.template is None) == (self.entity is None):
            raise ValueError("a placement names a `template` or an `entity`")
        if self.entity is not None and (self.id or self.overrides):
            raise ValueError(
                "`id` and `overrides` are for template copies; edit the "
                "entity's own file instead"
            )
        return self

    @property
    def source(self) -> str:
        """The template or entity it places."""
        placed = self.template or self.entity
        assert placed is not None  # checked by the validator
        return placed
