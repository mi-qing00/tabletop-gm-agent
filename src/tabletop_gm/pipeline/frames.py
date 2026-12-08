"""Builds console frames from what the engine returns (ADR 0040).

Design: the frame models live in `observe` and know nothing of the
engine; the pipeline, which sees both, fills them.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from tabletop_gm.core.entity import Controller as ControlledBy
from tabletop_gm.core.space.grid import Grid
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import COMMAND, CommandResult
from tabletop_gm.observe.protocol import (
    Call,
    CommandResultFrame,
    CoverSquare,
    Location,
)
from tabletop_gm.ruleset.commands import ACTOR


class NoPlayer(LookupError):
    """The state has no player character."""


def player_of(state: GameState) -> str:
    """Returns the player character's id.

    Args:
        state: The state.

    Returns:
        The first player-controlled character's id, by id.

    Raises:
        NoPlayer: If no character is controlled by the player.
    """
    players = sorted(
        e.id
        for e in state.entities.values()
        if e.controller == ControlledBy.PLAYER
    )
    if not players:
        raise NoPlayer("the world has no player character")
    return players[0]


def location_frame(grid: Grid) -> Location:
    """Returns the `location` frame of a grid.

    Args:
        grid: The location's grid in the current state.

    Returns:
        The frame, its squares sorted so equal grids give equal frames.
    """
    return Location(
        location=grid.location,
        bounds=grid.bounds,
        floor=sorted(grid.floor),
        movement_blocked=sorted(grid.movement_blocked),
        sight_blocked=sorted(grid.sight_blocked),
        cover=[
            CoverSquare(square=square, cover=cover)
            for square, cover in sorted(grid.cover.items())
        ],
    )


def command_result_frame(
    call: Call,
    result: CommandResult,
    *,
    actor: str | None = None,
    command: str | None = None,
    args: Mapping[str, str] | None = None,
) -> CommandResultFrame:
    """Returns the `command_result` frame of one engine call.

    Args:
        call: `begin`, `execute` or `end_turn`.
        result: What the call returned.
        actor: Who acted, for `execute`.
        command: The command's name, for `execute`.
        args: Its arguments besides the actor, for `execute`.

    Returns:
        The frame, with the full snapshot after the call.
    """
    return CommandResultFrame(
        call=call,
        actor=actor,
        command=command,
        args=dict(args or {}),
        state=result.state.model_dump(mode="json"),
        reactions=[_reaction(r) for r in result.reactions],
        **_described(result),
    )


def _described(result: CommandResult) -> dict[str, Any]:
    """The fields a result and a reaction's result share."""
    refusal = result.refusal
    view = result.turn
    return dict(
        command_id=_command_id(result),
        decided_by=result.decided_by,
        refusal=refusal.model_dump(mode="json") if refusal else None,
        events=[e.model_dump(mode="json") for e in result.events],
        resolutions=[r.model_dump(mode="json") for r in result.resolutions],
        turn=view.model_dump(mode="json") if view else None,
    )


def _reaction(result: CommandResult) -> dict[str, Any]:
    """A scripted reaction: the frame's fields but `state`, `reactions`."""
    done = next((e for e in result.events if e.type == COMMAND), None)
    # The command event's arguments include the actor; the frame's do not.
    bound: dict[str, str] = dict(done.data["args"]) if done else {}
    return {
        "call": "execute",
        "actor": done.data["actor"] if done else None,
        "command": done.data["command"] if done else None,
        "args": {k: v for k, v in bound.items() if k != ACTOR},
        **_described(result),
    }


def _command_id(result: CommandResult) -> str | None:
    """The id of the first command the result's events record."""
    return next(
        (e.command for e in result.events if e.type == COMMAND), None
    )


@dataclass
class GridWatch:
    """Remembers the player's grid as last sent (ADR 0040, hook 5).

    Attributes:
        player: The player character's id.
        last: The grid last sent; None before the first.
    """

    player: str
    last: Grid | None = None

    def changed(self, state: GameState) -> Grid | None:
        """Returns the player's grid if it differs from the last sent.

        A different location or a changed grid (a door opened) counts; the
        returned grid becomes the last sent.

        Args:
            state: The state now.

        Returns:
            The new grid, or None if nothing changed or the player is in no
            location.
        """
        location = state.location_of(self.player)
        if location is None:
            return None
        grid = Grid.build(state, location)
        if grid == self.last:
            return None
        self.last = grid
        return grid
