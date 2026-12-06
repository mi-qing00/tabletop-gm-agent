"""Move an item between inventories, or between an inventory and a place."""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.entity import LOCATION, WIELDING, Entity, EntityType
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


class TransferParams(BaseModel):
    """Parameters of `transfer`.

    Attributes:
        item: The item to move.
        to: A character (into its inventory) or a location (onto the
            ground there).
    """

    model_config = ConfigDict(extra="forbid")

    item: EntityRef
    to: EntityRef


def _not_here(item: Entity, receiver: Entity) -> Refusal:
    return Refusal(
        reason="not_here",
        message=f"{item.name} is not where {receiver.name} is",
    )


@effect("transfer")
class Transfer(Effect[TransferParams]):
    """Moves an item, keeping it in exactly one place (ADR 0022)."""

    Params = TransferParams

    def validate(
        self, ctx: EffectContext, params: TransferParams
    ) -> Refusal | None:
        """Checks the item can reach the receiver from where it is.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            `not_held` when dropping an item nobody holds, `not_here` when
            the item is somewhere else, or None.
        """
        item = lookup(ctx, params.item)
        if isinstance(item, Refusal):
            return item
        receiver = lookup(ctx, params.to)
        if isinstance(receiver, Refusal):
            return receiver
        if item.type != EntityType.ITEM:
            return Refusal(
                reason="not_an_item", message=f"{item.name} is not an item"
            )
        holder = ctx.state.holder_of(item.id)
        if receiver.type == EntityType.LOCATION:
            if holder is None:
                return Refusal(
                    reason="not_held", message=f"nobody is holding {item.name}"
                )
            if ctx.state.location_of(holder) != receiver.id:
                return _not_here(item, receiver)
            return None
        if receiver.type != EntityType.CHARACTER:
            return Refusal(
                reason="cannot_hold",
                message=f"{receiver.name} cannot hold things",
            )
        if holder == receiver.id:
            return Refusal(
                reason="already_held",
                message=f"{receiver.name} already has {item.name}",
            )
        here = receiver.relations.get(LOCATION)
        there = (
            ctx.state.location_of(holder)
            if holder
            else item.relations.get(LOCATION)
        )
        if here is None or there != here:
            return _not_here(item, receiver)
        return None

    def apply(self, ctx: EffectContext, params: TransferParams) -> Applied:
        """Takes the item from where it is and puts it with the receiver.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            The changed giver (or item) and receiver.
        """
        item = ctx.state.get(params.item)
        receiver = ctx.state.get(params.to)
        holder_id = ctx.state.holder_of(item.id)
        changed: list[Entity] = []
        if holder_id is not None:
            holder = ctx.state.get(holder_id)
            kept = [i for i in holder.inventory if i != item.id]
            giver = holder.with_inventory(*kept)
            if giver.relations.get(WIELDING) == item.id:
                giver = giver.with_relations(**{WIELDING: None})
            changed.append(giver)
            source = holder_id
        else:
            source = item.relations.get(LOCATION)
        if receiver.type == EntityType.LOCATION:
            changed.append(item.with_relations(**{LOCATION: receiver.id}))
        else:
            if holder_id is None:
                changed.append(item.with_relations(**{LOCATION: None}))
            changed.append(
                receiver.with_inventory(*receiver.inventory, item.id)
            )
        return Applied(
            changed=tuple(changed),
            result=EffectResult(
                effect=self.name,
                data={"item": item.id, "from": source, "to": receiver.id},
            ),
        )
