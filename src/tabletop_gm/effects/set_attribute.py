"""Set an attribute, within its bounds."""

from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, StrictStr

from tabletop_gm.core.entity import Attribute, Entity
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.effects.base import (
    Applied,
    Effect,
    EffectResult,
    Refusal,
    effect,
    lookup,
)
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.damage import HP
from tabletop_gm.ruleset.content import ATTITUDE

MAX_HP = "max_hp"
"""The attribute holding maximum hit points."""


class SetAttributeParams(BaseModel):
    """Parameters of `set_attribute`.

    Attributes:
        entity: Whose attribute.
        name: The attribute; the entity must already have it.
        value: The new value, of the same type as the old one.
    """

    model_config = ConfigDict(extra="forbid")

    entity: EntityRef
    name: str
    # Strict, so `true` never becomes 1.
    value: StrictBool | StrictInt | StrictStr


def _out_of_bounds(
    ctx: EffectContext, entity: Entity, name: str, value: Attribute
) -> str | None:
    """Describes why a value is out of bounds, or returns None."""
    old = entity.attributes[name]
    if type(value) is not type(old):
        return f"{name} is a {type(old).__name__}, not a {type(value).__name__}"
    if name == HP and isinstance(value, int):
        top = entity.number(MAX_HP, value)
        if not 0 <= value <= top:
            return f"hp must be between 0 and {top}"
    if name == ATTITUDE:
        scale = ctx.ruleset.label_set(ATTITUDE)
        if value not in scale:
            return f"attitude must be one of {scale}"
    return None


@effect("set_attribute")
class SetAttribute(Effect[SetAttributeParams]):
    """Sets an existing attribute to a value within its bounds."""

    Params = SetAttributeParams

    def validate(
        self, ctx: EffectContext, params: SetAttributeParams
    ) -> Refusal | None:
        """Refuses unknown attributes and out-of-bounds values.

        Bounds: hp within 0 and max_hp, attitude on the ruleset's scale, and
        any value the same type as before (so `open` stays a boolean).

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A refusal, or None.
        """
        entity = lookup(ctx, params.entity)
        if isinstance(entity, Refusal):
            return entity
        if params.name not in entity.attributes:
            return Refusal(
                reason="unknown_attribute",
                message=f"{entity.name} has no {params.name}",
            )
        problem = _out_of_bounds(ctx, entity, params.name, params.value)
        if problem is not None:
            return Refusal(reason="out_of_bounds", message=problem)
        return None

    def apply(self, ctx: EffectContext, params: SetAttributeParams) -> Applied:
        """Sets the attribute.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            The changed copy, with the value before and after.
        """
        entity = ctx.state.get(params.entity)
        before = entity.attributes[params.name]
        return Applied(
            changed=(entity.with_attributes(**{params.name: params.value}),),
            result=EffectResult(
                effect=self.name,
                data={
                    "entity": entity.id,
                    "name": params.name,
                    "before": before,
                    "after": params.value,
                },
            ),
        )
