"""Lower an entity's hp, never below zero; at zero it is defeated."""

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import DEFEATED, Tag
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

HP = "hp"
"""The attribute holding current hit points."""


class DamageParams(BaseModel):
    """Parameters of `damage`.

    Attributes:
        target: The entity to hurt.
        amount: Hit points to remove; never negative.
    """

    model_config = ConfigDict(extra="forbid")

    target: EntityRef
    amount: int = Field(ge=0)


@effect("damage", categories=frozenset({"harmful"}))
class Damage(Effect[DamageParams]):
    """Lowers the target's hp, never below zero."""

    Params = DamageParams

    def validate(
        self, ctx: EffectContext, params: DamageParams
    ) -> Refusal | None:
        """Refuses unknown, undamageable and already defeated targets.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A refusal, or None if the target can be hurt.
        """
        target = lookup(ctx, params.target)
        if isinstance(target, Refusal):
            return target
        if HP not in target.attributes:
            return Refusal(
                reason="not_damageable", message=f"{target.name} cannot be hurt"
            )
        if target.has_tag(DEFEATED):
            # Design: harmful commands against a defeated entity are refused
            # (ADR 0021).
            return Refusal(
                reason="already_defeated",
                message=f"{target.name} is already defeated",
            )
        return None

    def apply(self, ctx: EffectContext, params: DamageParams) -> Applied:
        """Lowers the target's hp, adding `defeated` when it reaches zero.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            The hurt copy of the target, with hp before and after and whether
            it was defeated.
        """
        target = ctx.state.get(params.target)
        before = target.number(HP)
        after = max(0, before - params.amount)
        hurt = target.with_attributes(hp=after)
        if after == 0:
            # Design: at 0 hp an entity is defeated and stays in place
            # (ADR 0021).
            hurt = hurt.with_tags(*hurt.tags, Tag(name=DEFEATED))
        result = EffectResult(
            effect=self.name,
            data={
                "target": target.id,
                "hp_before": before,
                "hp_after": after,
                "defeated": after == 0,
            },
        )
        return Applied(changed=(hurt,), result=result)
