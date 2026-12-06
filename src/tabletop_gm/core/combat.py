"""Combat state: initiative order, the round, and what has been used.

Design: in combat each turn is movement up to the actor's speed in feet,
split as it likes, and one action; the action may be spent on a dash, which
adds the speed again. Out of combat there are no limits
(ADR 0024).
"""

from collections.abc import Callable
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict

NO_MOVEMENT_LEFT = "no_movement_left"
"""Refusal reason: the current actor has no feet of movement left."""
NO_ACTION_LEFT = "no_action_left"
"""Refusal reason: the current actor has used its action this turn."""


class Cost(StrEnum):
    """What a command spends in a combat turn."""

    MOVE = "move"
    ACTION = "action"
    FREE = "free"


class Used(BaseModel):
    """What the current actor has spent this turn (ADR 0024).

    Attributes:
        feet_moved: Feet of movement spent.
        feet_allowed: Feet it may move: its speed, plus its speed again
            for each dash.
        action_used: Whether the action is spent.
    """

    model_config = ConfigDict(frozen=True)

    feet_moved: int = 0
    feet_allowed: int = 0
    action_used: bool = False

    @property
    def feet_left(self) -> int:
        """Feet of movement still to spend."""
        return max(0, self.feet_allowed - self.feet_moved)

    @property
    def may_move(self) -> bool:
        """Whether any movement is left."""
        return self.feet_left > 0

    @property
    def may_act(self) -> bool:
        """Whether the action is left."""
        return not self.action_used

    @property
    def done(self) -> bool:
        """Whether both the movement and the action are spent."""
        return not self.may_move and not self.may_act

    def refusal(self, cost: Cost) -> str | None:
        """Returns why a command of this cost can't be paid for, if so.

        Args:
            cost: The command's declared cost.

        Returns:
            `no_movement_left`, `no_action_left`, or None if it can be
            paid.
        """
        if cost == Cost.MOVE and not self.may_move:
            return NO_MOVEMENT_LEFT
        if cost == Cost.ACTION and not self.may_act:
            return NO_ACTION_LEFT
        return None

    def spend(self, cost: Cost, *, feet: int = 0, granted: int = 0) -> Self:
        """Returns what is used after paying for a command.

        Args:
            cost: The command's cost; `action` spends the action.
            feet: The feet its moves took.
            granted: Feet it adds to the allowance, e.g. a dash adds the
                actor's speed.

        Returns:
            The new record; this one is unchanged.
        """
        return self.model_copy(
            update={
                "feet_moved": self.feet_moved + feet,
                "feet_allowed": self.feet_allowed + granted,
                "action_used": self.action_used or cost == Cost.ACTION,
            }
        )


class Combat(BaseModel):
    """The state of a fight.

    Attributes:
        order: Combatant ids in initiative order.
        round: The round, from 1.
        current: Whose turn it is.
        used: What the current actor has spent.
    """

    model_config = ConfigDict(frozen=True)

    order: tuple[str, ...]
    round: int = 1
    current: str
    used: Used = Used()

    def advance(
        self, can_act: Callable[[str], bool], speed_of: Callable[[str], int]
    ) -> Self:
        """Returns the combat with the next actor's turn begun.

        Args:
            can_act: Whether a combatant can take a turn (not defeated).
            speed_of: A combatant's speed in feet, its movement for the
                turn.

        Returns:
            The next combatant in order who can act, with nothing used; the
            round goes up when the order wraps. Unchanged if nobody can act.
        """
        count = len(self.order)
        index = self.order.index(self.current)
        for position in range(index + 1, index + count + 1):
            candidate = self.order[position % count]
            if can_act(candidate):
                return self.model_copy(
                    update={
                        "current": candidate,
                        # Passing the end of the order starts a new round.
                        "round": self.round + position // count,
                        "used": Used(feet_allowed=speed_of(candidate)),
                    }
                )
        return self
