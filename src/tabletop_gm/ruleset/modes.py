"""Modes: how turns are ordered and what a turn may spend (ADR 0032).

Design: a mode is data in modes.yaml that names registered code: an order
strategy and, for a budget, a movement rule. A new mode is content; a new
way of ordering turns is one registered function.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.context import CommandContext
from tabletop_gm.core.entity import Entity
from tabletop_gm.core.registry import Registry
from tabletop_gm.ruleset.initiative import roll_initiative
from tabletop_gm.ruleset.stats import speed

if TYPE_CHECKING:
    # Only for annotations: content imports this module.
    from tabletop_gm.ruleset.content import Ruleset

FREEFORM = "freeform"
"""The mode play starts in, and returns to when combat ends."""
COMBAT = "combat"
"""The mode a fight switches to (ADR 0024)."""
NO_BUDGET = "none"
"""The budget of a mode where a turn may run any number of commands."""


class Budget(BaseModel):
    """What one turn may spend.

    Attributes:
        movement: The registered rule giving a character's feet per turn,
            e.g. "speed".
        actions: Actions per turn.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    movement: str
    actions: int = Field(ge=1)


class Mode(BaseModel):
    """One entry of modes.yaml.

    Attributes:
        order: The registered order strategy, e.g. "initiative".
        budget: What a turn may spend, or "none".
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    order: str
    budget: Literal["none"] | Budget


@dataclass(frozen=True)
class Ordered:
    """What an order strategy made.

    Attributes:
        order: The characters in turn order.
        initiative: Their initiative totals, where the order is rolled.
    """

    order: list[str]
    initiative: Mapping[str, int] = field(default_factory=dict[str, int])


OrderStrategy = Callable[[CommandContext, list[str]], Ordered]
"""Orders the characters taking turns; may roll and record events."""
MovementRule = Callable[[Entity, "Ruleset"], int]
"""A character's feet of movement per turn."""

ORDERS: Registry[OrderStrategy] = Registry("order strategy")
MOVEMENT_RULES: Registry[MovementRule] = Registry("movement rule")


@ORDERS.register("player_led")
def player_led(ctx: CommandContext, players: list[str]) -> Ordered:
    """Orders the player characters by id; reactions follow (ADR 0032).

    Args:
        ctx: The command context.
        players: The player characters who can act.

    Returns:
        The players, sorted by id.
    """
    return Ordered(order=sorted(players))


@ORDERS.register("initiative")
def initiative(ctx: CommandContext, participants: list[str]) -> Ordered:
    """Rolls initiative for everyone taking part (ADR 0024).

    Args:
        ctx: The command context; supplies the dice and records the rolls.
        participants: Everyone taking part.

    Returns:
        The participants in initiative order, with their totals.
    """
    rolls = roll_initiative(ctx, participants)
    return Ordered(
        order=[r.entity for r in rolls],
        initiative={r.entity: r.total.value for r in rolls},
    )


MOVEMENT_RULES.add("speed", speed)


def mode_problems(modes: Mapping[str, Mode]) -> list[str]:
    """Checks that the modes the rules need exist and name registered code.

    Args:
        modes: The ruleset's modes by name.

    Returns:
        One message per problem.
    """
    found = [
        f"modes.yaml needs a '{name}' mode"
        for name in (FREEFORM, COMBAT)
        if name not in modes
    ]
    for name, mode in modes.items():
        if mode.order not in ORDERS:
            found.append(
                f"mode '{name}': order '{mode.order}' is not registered "
                f"{ORDERS.names()}"
            )
        budget = mode.budget
        if budget != NO_BUDGET and budget.movement not in MOVEMENT_RULES:
            found.append(
                f"mode '{name}': movement rule '{budget.movement}' is not "
                f"registered {MOVEMENT_RULES.names()}"
            )
    return found
