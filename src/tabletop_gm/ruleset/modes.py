"""Modes: how turns are ordered and what a turn may spend (ADR 0032).

Design: a mode is data in modes.yaml that names registered code: an order
strategy and, for a budget, a movement rule. A new mode is content; a new
way of ordering turns is one registered function. Strategies that are
combat rules, such as `initiative`, register from `procedures`, so the
engine checks order names, not the loader (ADR 0007).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.context import CommandContext
from tabletop_gm.core.entity import Entity
from tabletop_gm.core.registry import Registry
from tabletop_gm.ruleset.stats import speed

if TYPE_CHECKING:
    # Only for annotations: content imports this module.
    from tabletop_gm.ruleset.content import Ruleset

FREEFORM = "freeform"
"""The mode play starts in, and returns to when combat ends."""
COMBAT = "combat"
"""The mode a fight switches to (ADR 0024)."""
PLAYER_LED = "player_led"
"""The order where players act, then reaction turns follow (ADR 0032)."""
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


@ORDERS.register(PLAYER_LED)
def player_led(ctx: CommandContext, players: list[str]) -> Ordered:
    """Orders the player characters by id; reactions follow (ADR 0032).

    Args:
        ctx: The command context.
        players: The player characters who can act.

    Returns:
        The players, sorted by id.
    """
    return Ordered(order=sorted(players))


MOVEMENT_RULES.add("speed", speed)


def mode_problems(modes: Mapping[str, Mode]) -> list[str]:
    """Checks that the needed modes exist and name registered movement rules.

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
        budget = mode.budget
        if budget != NO_BUDGET and budget.movement not in MOVEMENT_RULES:
            found.append(
                f"mode '{name}': movement rule '{budget.movement}' is not "
                f"registered {MOVEMENT_RULES.names()}"
            )
    return found


def order_problems(modes: Mapping[str, Mode]) -> list[str]:
    """Checks that every mode names a registered order strategy.

    Design: run by the engine, once `procedures` has registered its
    strategies; the loader cannot see them (ADR 0007).

    Args:
        modes: The ruleset's modes by name.

    Returns:
        One message per problem.
    """
    return [
        f"mode '{name}': order '{mode.order}' is not registered "
        f"{ORDERS.names()}"
        for name, mode in modes.items()
        if mode.order not in ORDERS
    ]
