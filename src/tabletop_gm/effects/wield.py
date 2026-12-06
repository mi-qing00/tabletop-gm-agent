"""Take up an item from one's inventory as the weapon one fights with."""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.entity import WIELDING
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


class WieldParams(BaseModel):
    """Parameters of `wield`.

    Attributes:
        wielder: The character.
        item: An item in its inventory.
    """

    model_config = ConfigDict(extra="forbid")

    wielder: EntityRef
    item: EntityRef


@effect("wield")
class Wield(Effect[WieldParams]):
    """Sets the wielder's `wielding` relation (ADR 0021)."""

    Params = WieldParams

    def validate(
        self, ctx: EffectContext, params: WieldParams
    ) -> Refusal | None:
        """Refuses items the wielder doesn't carry.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A refusal, or None.
        """
        wielder = lookup(ctx, params.wielder)
        if isinstance(wielder, Refusal):
            return wielder
        if params.item not in wielder.inventory:
            return Refusal(
                reason="not_held",
                message=f"{wielder.name} is not carrying {params.item}",
            )
        return None

    def apply(self, ctx: EffectContext, params: WieldParams) -> Applied:
        """Sets the relation.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            The changed wielder, with what it wielded before.
        """
        wielder = ctx.state.get(params.wielder)
        return Applied(
            changed=(wielder.with_relations(**{WIELDING: params.item}),),
            result=EffectResult(
                effect=self.name,
                data={
                    "wielder": wielder.id,
                    "item": params.item,
                    "before": wielder.relations.get(WIELDING),
                },
            ),
        )
