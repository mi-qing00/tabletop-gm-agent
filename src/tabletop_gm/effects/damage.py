"""Example primitive: lower an entity's hp, never below zero."""

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.context import Context
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.state import UnknownEntity
from tabletop_gm.effects.base import (
    Applied,
    Effect,
    EffectResult,
    Refusal,
    effect,
)


class DamageParams(BaseModel):
    """Parameters of `damage`.

    Attributes:
        target: The entity to hurt.
        amount: Hit points to remove; never negative.
    """

    model_config = ConfigDict(extra="forbid")

    target: EntityRef
    amount: int = Field(ge=0)


@effect("damage", categories=frozenset({"hostile"}))
class Damage(Effect[DamageParams]):
    """Lowers the target's hp, never below zero."""

    Params = DamageParams

    def validate(self, ctx: Context, params: DamageParams) -> Refusal | None:
        """Refuses unknown targets and targets without hp.

        Args:
            ctx: The turn's context.
            params: Validated parameters.

        Returns:
            A refusal, or None if the target can be hurt.
        """
        try:
            target = ctx.state.get(params.target)
        except UnknownEntity:
            return Refusal(
                reason="unknown_target", message=f"there is no {params.target}"
            )
        if "hp" not in target.attributes:
            return Refusal(
                reason="not_damageable", message=f"{target.name} cannot be hurt"
            )
        return None

    def apply(self, ctx: Context, params: DamageParams) -> Applied:
        """Lowers the target's hp.

        Args:
            ctx: The turn's context.
            params: Validated parameters.

        Returns:
            The hurt copy of the target, with hp before and after and whether
            it was defeated.
        """
        target = ctx.state.get(params.target)
        before = target.number("hp")
        after = max(0, before - params.amount)
        result = EffectResult(
            effect=self.name,
            data={
                "target": target.id,
                "hp_before": before,
                "hp_after": after,
                "defeated": after == 0,
            },
        )
        hurt = target.with_attributes(hp=after)
        return Applied(changed=(hurt,), result=result)
