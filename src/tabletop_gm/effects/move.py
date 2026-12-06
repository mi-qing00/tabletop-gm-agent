"""Move an entity one range band closer, or through an exit."""

from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from tabletop_gm.core.entity import LOCATION, Entity, Exit
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.requirements import evaluate
from tabletop_gm.core.state import Band, DifferentLocations
from tabletop_gm.effects.base import (
    Applied,
    BandChange,
    Effect,
    EffectResult,
    Refusal,
    effect,
    lookup,
)
from tabletop_gm.effects.context import EffectContext

# One step closer: far to near, near to engaged (ADR 0011).
_CLOSER = {Band.FAR: Band.NEAR, Band.NEAR: Band.ENGAGED}


class MoveParams(BaseModel):
    """Parameters of `move`: exactly one of `toward` and `through`.

    Attributes:
        mover: The entity moving.
        toward: An entity in the same location to close one band on.
        through: The direction of an exit to leave by.
    """

    model_config = ConfigDict(extra="forbid")

    mover: EntityRef
    toward: EntityRef | None = None
    through: str | None = None

    @model_validator(mode="after")
    def _one_way(self) -> Self:
        if (self.toward is None) == (self.through is None):
            raise ValueError("give exactly one of `toward` and `through`")
        return self


def _exit(ctx: EffectContext, mover: Entity, direction: str) -> Exit | None:
    location = mover.relations.get(LOCATION)
    if location is None or location not in ctx.state.entities:
        return None
    return ctx.state.get(location).exits.get(direction)


@effect("move")
class Move(Effect[MoveParams]):
    """Closes one band on an entity, or changes location through an exit."""

    Params = MoveParams

    def validate(
        self, ctx: EffectContext, params: MoveParams
    ) -> Refusal | None:
        """Checks the target is here and not engaged, or the exit is open.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A refusal, or None if the move may happen.
        """
        mover = lookup(ctx, params.mover)
        if isinstance(mover, Refusal):
            return mover
        if params.toward is not None:
            return self._validate_toward(ctx, mover, params.toward)
        assert params.through is not None
        return self._validate_through(ctx, mover, params.through)

    def _validate_toward(
        self, ctx: EffectContext, mover: Entity, toward: str
    ) -> Refusal | None:
        target = lookup(ctx, toward)
        if isinstance(target, Refusal):
            return target
        if target.id == mover.id:
            return Refusal(
                reason="cannot_approach_self",
                message=f"{mover.name} cannot move toward itself",
            )
        try:
            band = ctx.state.band_between(mover.id, target.id)
        except DifferentLocations:
            return Refusal(
                reason="different_location",
                message=f"{target.name} is not here",
            )
        if band == Band.ENGAGED:
            return Refusal(
                reason="already_engaged",
                message=f"{mover.name} is already engaged with {target.name}",
            )
        return None

    def _validate_through(
        self, ctx: EffectContext, mover: Entity, direction: str
    ) -> Refusal | None:
        way = _exit(ctx, mover, direction)
        if way is None:
            return Refusal(
                reason="unknown_exit", message=f"there is no way {direction}"
            )
        if way.requires is None:
            return None
        result = evaluate(way.requires, ctx.state, mover.id)
        if result.holds:
            return None
        blocker = way.blocked_by
        name = ctx.state.get(blocker).name if blocker else "something"
        return Refusal(
            reason="exit_blocked",
            message=f"the way {direction} is blocked by {name}",
            details={
                "direction": direction,
                "failed": result.failed.model_dump(mode="json")
                if result.failed
                else None,
                "blocked_by": blocker,
            },
        )

    def apply(self, ctx: EffectContext, params: MoveParams) -> Applied:
        """Moves the mover.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            For `toward`, the new band. For `through`, the moved copy; it
            starts `far` from everything in its new location.
        """
        mover = ctx.state.get(params.mover)
        if params.toward is not None:
            before = ctx.state.band_between(mover.id, params.toward)
            after = _CLOSER[before]
            return Applied(
                bands=(
                    BandChange(
                        first=mover.id, second=params.toward, band=after
                    ),
                ),
                result=EffectResult(
                    effect=self.name,
                    data={
                        "mover": mover.id,
                        "toward": params.toward,
                        "band_before": before,
                        "band_after": after,
                    },
                ),
            )
        assert params.through is not None
        way = _exit(ctx, mover, params.through)
        assert way is not None
        moved = mover.with_relations(**{LOCATION: way.to})
        # Design: arriving somewhere, the mover is far from everything there
        # (ADR 0011); bands from the old location are dropped.
        dropped = tuple(
            BandChange(first=mover.id, second=other, band=None)
            for other in ctx.state.banded_with(mover.id)
        )
        return Applied(
            changed=(moved,),
            bands=dropped,
            result=EffectResult(
                effect=self.name,
                data={
                    "mover": mover.id,
                    "through": params.through,
                    "from": mover.relations.get(LOCATION),
                    "to": way.to,
                },
            ),
        )
