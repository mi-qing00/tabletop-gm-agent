"""Move a character along a path: toward, away from, or out (ADR 0029).

Design: a model names an intent, never a square (ADR 0001); this effect
turns the intent into a path over the location's grid and cuts it at the
feet the mover has left in combat (ADR 0024). Out of combat a player's move
stops on the first square where combat would start.
"""

from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from tabletop_gm.core.entity import LOCATION, Controller, Entity, Exit
from tabletop_gm.core.events import Event
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.requirements import evaluate
from tabletop_gm.core.space.geometry import Point
from tabletop_gm.core.space.grid import Grid, squares_of
from tabletop_gm.core.space.path import (
    Occupancy,
    Path,
    cut_to_budget,
    farthest_reachable,
    find_path,
    nearest_free,
    squares_within,
)
from tabletop_gm.effects.base import (
    Applied,
    Effect,
    EffectResult,
    Refusal,
    effect,
    lookup,
)
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.ruleset.participation import would_start_combat
from tabletop_gm.ruleset.stats import reach, wielded

MOVE_EVENT = "effect.move"
"""The type of event a move records."""
FEET = "feet"
"""The event field holding the feet a move spent."""
MOVER = "mover"
"""The event field naming who moved."""


class MoveParams(BaseModel):
    """Parameters of `move`: exactly one of the three intents.

    Attributes:
        mover: The character moving.
        toward: An entity here to get within the mover's reach of.
        away_from: An entity here to get as far from as possible.
        through: The direction of an exit to walk to and leave by.
    """

    model_config = ConfigDict(extra="forbid")

    mover: EntityRef
    toward: EntityRef | None = None
    away_from: EntityRef | None = None
    through: str | None = None

    @model_validator(mode="after")
    def _one_intent(self) -> Self:
        given = [self.toward, self.away_from, self.through]
        if sum(value is not None for value in given) != 1:
            raise ValueError(
                "give exactly one of `toward`, `away_from` and `through`"
            )
        return self


def spent_by(events: list[Event], mover: str) -> int:
    """Returns the feet a mover's moves among some events took.

    Args:
        events: Events of one command.
        mover: The character.

    Returns:
        The total of their `feet`.
    """
    total = 0
    for event in events:
        if event.type == MOVE_EVENT and event.data.get(MOVER) == mover:
            total += int(event.data.get(FEET, 0))
    return total


def budget_of(ctx: EffectContext, mover: str) -> int | None:
    """Returns the feet a mover may still spend in this command.

    Args:
        ctx: The command context.
        mover: The character.

    Returns:
        On its turn in a mode with a budget: its feet left, less what
        earlier moves in this command took. Otherwise None, for no limit.
    """
    turns = ctx.state.turn_order
    if turns is None or turns.current != mover or turns.used is None:
        return None
    return max(0, turns.used.feet_left - spent_by(ctx.events, mover))


def _until_combat(
    ctx: EffectContext, grid: Grid, mover: Entity, path: Path
) -> Path:
    """Cuts an unlimited player move where combat would start.

    Design: out of combat a move stops on the first square where a hostile
    character would see the mover and join (ADR 0024, ADR 0029).
    """
    if mover.controller != Controller.PLAYER:
        return path
    for index, square in enumerate(path.squares):
        if would_start_combat(ctx.state, ctx.ruleset, grid, mover.id, square):
            return Path(
                squares=path.squares[: index + 1],
                costs=path.costs[: index + 1],
            )
    return path


def _exit(ctx: EffectContext, mover: Entity, direction: str) -> Exit | None:
    location = mover.relations.get(LOCATION)
    if location is None or location not in ctx.state.entities:
        return None
    return ctx.state.get(location).exits.get(direction)


def _no_path(mover: Entity, goal: str) -> Refusal:
    return Refusal(
        reason="no_path", message=f"{mover.name} can find no way to {goal}"
    )


class _Plan(BaseModel):
    """What a move will do, worked out before it happens."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    path: Path
    stopped_short: bool
    leaves: bool = False


@effect("move")
class Move(Effect[MoveParams]):
    """Walks a character along the path its intent gives."""

    Params = MoveParams

    def validate(
        self, ctx: EffectContext, params: MoveParams
    ) -> Refusal | None:
        """Checks that the intent can be followed at all.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A refusal, or None if the move may happen.
        """
        mover = lookup(ctx, params.mover)
        if isinstance(mover, Refusal):
            return mover
        planned = self._plan(ctx, mover, params)
        return planned if isinstance(planned, Refusal) else None

    def apply(self, ctx: EffectContext, params: MoveParams) -> Applied:
        """Moves the mover along its path.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            The moved copy. Its event holds the path, the feet spent and
            `stopped_short`, true when the budget ran out first.
        """
        mover = ctx.state.get(params.mover)
        planned = self._plan(ctx, mover, params)
        assert not isinstance(planned, Refusal)  # checked by validate
        path = planned.path
        moved = mover
        if path.end is not None:
            moved = moved.model_copy(update={"position": path.end})
        data: dict[str, object] = {
            MOVER: mover.id,
            **params.model_dump(exclude={"mover"}, exclude_none=True),
            "start": _listed(mover.position),
            "path": [list(square) for square in path.squares],
            FEET: path.feet,
            "stopped_short": planned.stopped_short,
        }
        if planned.leaves:
            assert params.through is not None
            moved = self._arrive(ctx, moved, params.through)
            data |= {
                "from": mover.relations.get(LOCATION),
                "to": moved.relations.get(LOCATION),
                "arrived_at": _listed(moved.position),
            }
        return Applied(
            changed=(moved,),
            result=EffectResult(effect=self.name, data=data),
        )

    def _plan(
        self, ctx: EffectContext, mover: Entity, params: MoveParams
    ) -> _Plan | Refusal:
        if params.through is not None:
            return self._plan_through(ctx, mover, params.through)
        other_id = params.toward or params.away_from
        assert other_id is not None  # one intent, checked by the model
        other = lookup(ctx, other_id)
        if isinstance(other, Refusal):
            return other
        if other.id == mover.id:
            return Refusal(
                reason="cannot_approach_self",
                message=f"{mover.name} cannot move relative to itself",
            )
        location = mover.relations.get(LOCATION)
        if location is None or ctx.state.location_of(other.id) != location:
            return Refusal(
                reason="different_location",
                message=f"{other.name} is not here",
            )
        if mover.position is None or not squares_of(other):
            return _no_path(mover, other.name)
        grid = Grid.build(ctx.state, location)
        budget = budget_of(ctx, mover.id)
        if params.toward is not None:
            return self._plan_toward(ctx, grid, mover, other, budget)
        return self._plan_away(ctx, grid, mover, other, budget)

    def _plan_toward(
        self,
        ctx: EffectContext,
        grid: Grid,
        mover: Entity,
        target: Entity,
        budget: int | None,
    ) -> _Plan | Refusal:
        assert mover.position is not None
        # Design: `toward` stops within the mover's reach (ADR 0029).
        within = reach(wielded(ctx.state, mover), ctx.ruleset)
        goals = squares_within(grid, squares_of(target), within)
        if mover.position in goals:
            return Refusal(
                reason="already_there",
                message=f"{mover.name} is already beside {target.name}",
            )
        path = find_path(grid, mover.position, goals, mover.id, ctx.state)
        if path is None:
            return _no_path(mover, target.name)
        return _cut(ctx, grid, mover, path, budget)

    def _plan_away(
        self,
        ctx: EffectContext,
        grid: Grid,
        mover: Entity,
        threat: Entity,
        budget: int | None,
    ) -> _Plan | Refusal:
        assert mover.position is not None
        if budget == 0:
            return _no_movement_left(mover)
        away = squares_of(threat)
        path = farthest_reachable(
            grid, mover.position, away, budget, mover.id, ctx.state
        )
        if not path.squares:
            return Refusal(
                reason="already_there",
                message=f"{mover.name} can get no farther from {threat.name}",
            )
        unlimited = farthest_reachable(
            grid, mover.position, away, None, mover.id, ctx.state
        )
        if budget is None:
            path = _until_combat(ctx, grid, mover, path)
        return _Plan(path=path, stopped_short=unlimited.end != path.end)

    def _plan_through(
        self, ctx: EffectContext, mover: Entity, direction: str
    ) -> _Plan | Refusal:
        way = _exit(ctx, mover, direction)
        if way is None:
            return Refusal(
                reason="unknown_exit", message=f"there is no way {direction}"
            )
        blocked = _blocked(ctx, mover, way, direction)
        if blocked is not None:
            return blocked
        location = mover.relations.get(LOCATION)
        assert location is not None  # the exit was found through it
        if way.at is None or mover.position is None:
            # A location without a grid: leave at once.
            return _Plan(path=Path((), ()), stopped_short=False, leaves=True)
        grid = Grid.build(ctx.state, location)
        path = find_path(grid, mover.position, {way.at}, mover.id, ctx.state)
        if path is None:
            return _no_path(mover, f"the way {direction}")
        planned = _cut(ctx, grid, mover, path, budget_of(ctx, mover.id))
        if isinstance(planned, Refusal):
            return planned
        # Design: the mover leaves only if it reaches the exit square this
        # turn; otherwise it stops on the way (ADR 0029).
        return planned.model_copy(update={"leaves": not planned.stopped_short})

    def _arrive(
        self, ctx: EffectContext, mover: Entity, direction: str
    ) -> Entity:
        """Puts the mover in the location an exit leads to.

        It stands on the exit there that leads back, or the nearest free
        square to it; in a location without a grid it has no position.
        """
        origin = mover.relations.get(LOCATION)
        way = _exit(ctx, mover, direction)
        assert way is not None and origin is not None
        destination = ctx.state.get(way.to)
        arrived = mover.with_relations(**{LOCATION: way.to})
        if destination.size is None:
            return arrived.model_copy(update={"position": None})
        back = sorted(
            (name, exit_.at)
            for name, exit_ in destination.exits.items()
            if exit_.to == origin and exit_.at is not None
        )
        wanted: Point = back[0][1] if back else (0, 0)
        grid = Grid.build(ctx.state, way.to)
        occupied = Occupancy.of(ctx.state, way.to, mover.id).occupied
        square = nearest_free(grid, wanted, occupied)
        return arrived.model_copy(update={"position": square})


def _listed(position: Point | None) -> list[int] | None:
    return None if position is None else list(position)


def _no_movement_left(mover: Entity) -> Refusal:
    return Refusal(
        reason="no_movement_left",
        message=f"{mover.name} has no movement left this turn",
    )


def _cut(
    ctx: EffectContext,
    grid: Grid,
    mover: Entity,
    path: Path,
    budget: int | None,
) -> _Plan | Refusal:
    if budget == 0 and path.squares:
        return _no_movement_left(mover)
    occupied = Occupancy.of(ctx.state, grid.location, mover.id).occupied
    walked = cut_to_budget(path, budget, occupied)
    if budget is None:
        stopped = _until_combat(ctx, grid, mover, walked)
        walked = cut_to_budget(stopped, stopped.feet, occupied)
    if path.squares and not walked.squares:
        return _no_movement_left(mover)
    return _Plan(path=walked, stopped_short=walked != path)


def _blocked(
    ctx: EffectContext, mover: Entity, way: Exit, direction: str
) -> Refusal | None:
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
