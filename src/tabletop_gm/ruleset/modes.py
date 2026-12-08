"""Modes: how turns are ordered and what a turn may spend (ADR 0032).

Design: a mode is data in modes.yaml that names registered code: an order
strategy and, for a budget, a movement rule. A new mode is content; a new
way of ordering turns is one registered function. Strategies that are
combat rules, such as `initiative`, register from `procedures`, so the
names are checked where every registry is filled: by `gm-lint` and when
an `Engine` is built (ADR 0032, ADR 0033).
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


PER_MESSAGE = "per_message"
"""A fully handled message ends the player's turn (freeform)."""
UNTIL_SPENT = "until_spent"
"""The player's turn waits for more messages until spent or ended (combat)."""

PlayerTurn = Literal["per_message", "until_spent"]
"""What a fully handled player message means for the turn (ADR 0032)."""


class Mode(BaseModel):
    """One entry of modes.yaml.

    Attributes:
        order: The registered order strategy, e.g. "initiative".
        budget: What a turn may spend, or "none".
        player_turn: When a player's turn ends: after each message
            (`per_message`), or only on `end_turn` or a spent budget
            (`until_spent`) (ADR 0032 amendment).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    order: str
    budget: Literal["none"] | Budget
    player_turn: PlayerTurn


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
    """Checks that the modes the rules need exist.

    The names a mode gives (order, movement rule) are checked by `gm-lint`,
    where every registry is filled (ADR 0033).

    Args:
        modes: The ruleset's modes by name.

    Returns:
        One message per problem.
    """
    return [
        f"modes.yaml needs a '{name}' mode"
        for name in (FREEFORM, COMBAT)
        if name not in modes
    ]


def registry_problems(modes: Mapping[str, Mode]) -> list[str]:
    """Checks that each mode's order and movement rule are registered.

    Call it once the registries are filled (after importing `procedures`):
    `gm-lint` reports the problems and `Engine` refuses to start on them
    (ADR 0032).

    Args:
        modes: The ruleset's modes by name.

    Returns:
        One message per problem, naming the mode.
    """
    found: list[str] = []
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
