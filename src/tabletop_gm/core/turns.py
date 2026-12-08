"""The turn order: the mode, who goes when, and what a turn has spent.

Design: every mode runs turns and rounds; a mode only chooses how the order
is made and what a turn may spend (ADR 0032). In combat a turn is movement
up to the actor's speed, split as it likes, and one action, which a dash
spends on more movement (ADR 0024).
"""

from collections.abc import Mapping
from enum import StrEnum
from typing import Annotated, Any, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
)

from tabletop_gm.core.entity import freeze

NO_MOVEMENT_LEFT = "no_movement_left"
"""Refusal reason: the current actor has no feet of movement left."""
NO_ACTION_LEFT = "no_action_left"
"""Refusal reason: the current actor has used its actions this turn."""


class Cost(StrEnum):
    """What a command spends in a turn with a budget."""

    MOVE = "move"
    ACTION = "action"
    FREE = "free"


class Used(BaseModel):
    """What the current actor has spent this turn (ADR 0024).

    Attributes:
        feet_moved: Feet of movement spent.
        feet_allowed: Feet it may move: its movement for the turn, plus
            that again for each dash.
        actions_used: Actions spent.
        actions_allowed: Actions the mode allows a turn.
    """

    model_config = ConfigDict(frozen=True)

    feet_moved: int = 0
    feet_allowed: int = 0
    actions_used: int = 0
    actions_allowed: int = 1

    @property
    def feet_left(self) -> int:
        """Feet of movement still to spend."""
        return max(0, self.feet_allowed - self.feet_moved)

    @property
    def actions_left(self) -> int:
        """Actions still to spend."""
        return max(0, self.actions_allowed - self.actions_used)

    @property
    def may_move(self) -> bool:
        """Whether any movement is left."""
        return self.feet_left > 0

    @property
    def may_act(self) -> bool:
        """Whether an action is left."""
        return self.actions_left > 0

    @property
    def done(self) -> bool:
        """Whether both the movement and the actions are spent."""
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
            cost: The command's cost; `action` spends an action.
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
                "actions_used": self.actions_used
                + (1 if cost == Cost.ACTION else 0),
            }
        )


Totals = Annotated[
    Mapping[str, int],
    AfterValidator(freeze),
    PlainSerializer(dict, return_type=dict[str, int]),
]
"""Initiative totals by character: read-only, serialised as a dict."""


class Cause(BaseModel):
    """The command or attempt that fired a trigger.

    Design: kept with the reaction so the reacting character can be told
    what it reacts to, even when that came in an earlier message (ADR 0035
    amendment).

    Attributes:
        command: The command's name.
        args: Its arguments besides the actor.
        refusal: The refusal's reason, for a refused attempt.
    """

    model_config = ConfigDict(frozen=True)

    command: str
    args: dict[str, str] = Field(default_factory=dict[str, str])
    refusal: str | None = None


class Reaction(BaseModel):
    """A reaction turn owed to a GM character whose trigger fired (ADR 0033).

    Attributes:
        character: Who reacts.
        trigger: What fired, e.g. "addressed".
        response: What its `reacts_to` says: a command name or `agent`.
        source: Who acted to fire it.
        cause: What the source did, if known.
    """

    model_config = ConfigDict(frozen=True)

    character: str
    trigger: str
    response: str
    source: str
    cause: Cause | None = None


class TurnOrder(BaseModel):
    """Who acts when, in the current mode (ADR 0032).

    Attributes:
        mode: The mode's name in modes.yaml, e.g. "freeform" or "combat".
        order: The characters who take turns, in order.
        round: The round in this mode, from 1.
        current: Whose turn it is.
        used: What the current actor has spent; None in a mode without a
            budget.
        initiative: Each participant's initiative total, so a character
            joining later can be placed among them (ADR 0024).
        reactions: Reaction turns still owed this round, in order; in
            `player_led` order they follow the players' turns (ADR 0032).
        reacting: The reaction whose turn it is, if it is one; its
            character is then `current` though not in `order`.
    """

    model_config = ConfigDict(frozen=True)

    mode: str
    order: tuple[str, ...]
    round: int = 1
    current: str
    used: Used | None = None
    initiative: Totals = Field(default_factory=lambda: freeze({}))
    reactions: tuple[Reaction, ...] = ()
    reacting: Reaction | None = None

    def __deepcopy__(self, memo: dict[int, Any] | None = None) -> Self:
        """Returns this turn order itself.

        Design: it is immutable, so copying a state shares it (ADR 0014).

        Args:
            memo: Unused; part of the deepcopy protocol.

        Returns:
            This turn order.
        """
        return self
