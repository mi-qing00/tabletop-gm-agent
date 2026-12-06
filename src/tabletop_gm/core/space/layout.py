"""Layouts: where things start in a location (ADR 0031).

Design: a location lists its starting placements, each a copy of a reusable
template or a unique entity from its own file, like stamps in a map editor.
Loading a world turns them into entities with positions; the game state
then holds the live positions and nothing writes back to the layout.
"""

from typing import TYPE_CHECKING, Self

from pydantic import BaseModel, ConfigDict, model_validator

from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.space.geometry import NORTH, Facing, Point, Size

if TYPE_CHECKING:
    # Design: `Overrides` has an entity's field types, so it lives in
    # core/entity.py, which rebuilds `Placement` once it exists.
    from tabletop_gm.core.entity import Overrides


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
        overrides: For copies: entity fields replacing the template's,
            with mappings such as `attributes` merged key by key.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    template: EntityRef | None = None
    entity: EntityRef | None = None
    at: Point
    facing: Facing = NORTH
    size: Size | None = None
    id: EntityRef | None = None
    overrides: "Overrides | None" = None

    @model_validator(mode="after")
    def _template_or_entity(self) -> Self:
        if (self.template is None) == (self.entity is None):
            raise ValueError("a placement names a `template` or an `entity`")
        if self.entity is not None and (
            self.id is not None or self.overrides is not None
        ):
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
