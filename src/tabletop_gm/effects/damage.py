"""Example primitive: lower an entity's hp, never below zero."""

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.context import Context
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.state import UnknownEntity
from tabletop_gm.effects.base import Effect, EffectResult, Refusal, effect


class DamageParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: EntityRef
    amount: int = Field(ge=0)


@effect("damage", categories=frozenset({"hostile"}))
class Damage(Effect[DamageParams]):
    Params = DamageParams

    def validate(self, ctx: Context, params: DamageParams) -> Refusal | None:
        try:
            target = ctx.state.get(params.target)
        except UnknownEntity:
            return Refusal(reason="unknown_target", message=f"there is no {params.target}")
        if "hp" not in target.attributes:
            return Refusal(reason="not_damageable", message=f"{target.name} cannot be hurt")
        return None

    def apply(self, ctx: Context, params: DamageParams) -> EffectResult:
        target = ctx.state.get(params.target)
        before = target.number("hp")
        after = max(0, before - params.amount)
        target.attributes["hp"] = after
        return EffectResult(
            effect=self.name,
            data={"target": target.id, "hp_before": before, "hp_after": after, "defeated": after == 0},
        )
