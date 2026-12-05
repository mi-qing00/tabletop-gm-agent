"""Combat state: initiative order, the round, and what has been used.

Design: in combat each turn is one move and one action; the action may be
spent on a second move (a dash). Out of combat there are no limits
(ADR 0024).
"""

from collections.abc import Callable
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict

NO_MOVE_LEFT = "no_move_left"
"""Refusal reason: the current actor has no move left this turn."""
NO_ACTION_LEFT = "no_action_left"
"""Refusal reason: the current actor has used its action this turn."""

_DASH_MOVES = 1


class Cost(StrEnum):
    """What an authored action spends in a combat turn."""

    MOVE = "move"
    ACTION = "action"
    FREE = "free"


class Used(BaseModel):
    """What the current actor has spent this turn.

    Attributes:
        moves: Moves taken.
        action: Whether the action is spent.
        dashed: Whether the action was spent on a second move.
    """

    model_config = ConfigDict(frozen=True)

    moves: int = 0
    action: bool = False
    dashed: bool = False

    @property
    def moves_allowed(self) -> int:
        """One move, plus one more after a dash."""
        return 1 + (_DASH_MOVES if self.dashed else 0)

    @property
    def may_move(self) -> bool:
        """Whether a move is left."""
        return self.moves < self.moves_allowed

    @property
    def may_act(self) -> bool:
        """Whether the action is left."""
        return not self.action

    @property
    def done(self) -> bool:
        """Whether both the move(s) and the action are spent."""
        return not self.may_move and not self.may_act

    def refusal(self, cost: Cost) -> str | None:
        """Returns why an action of this cost can't be paid for, if so.

        Args:
            cost: The action's declared cost.

        Returns:
            `no_move_left`, `no_action_left`, or None if it can be paid.
        """
        if cost == Cost.MOVE and not self.may_move:
            return NO_MOVE_LEFT
        if cost == Cost.ACTION and not self.may_act:
            return NO_ACTION_LEFT
        return None

    def spend(self, cost: Cost, *, grants_move: bool = False) -> Self:
        """Returns what is used after paying for an action.

        Args:
            cost: The action's cost.
            grants_move: Whether the action is a dash: it gives a second
                move.

        Returns:
            The new record; this one is unchanged.
        """
        return self.model_copy(
            update={
                "moves": self.moves + (1 if cost == Cost.MOVE else 0),
                "action": self.action or cost == Cost.ACTION,
                "dashed": self.dashed or grants_move,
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

    def advance(self, can_act: Callable[[str], bool]) -> Self:
        """Returns the combat with the next actor's turn begun.

        Args:
            can_act: Whether a combatant can take a turn (not defeated).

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
                        "used": Used(),
                    }
                )
        return self
