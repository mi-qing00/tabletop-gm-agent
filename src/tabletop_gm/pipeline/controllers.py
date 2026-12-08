"""Controllers: who answers for a character on its turn (ADR 0032).

Design: the engine runs commands but never decides who chooses them; a
controller does. Players, scripted behaviours (ADR 0025) and, from M3,
models are interchangeable behind one protocol.
"""

from collections.abc import Mapping
from enum import Enum
from typing import Final, Literal, Protocol

from tabletop_gm.behaviours import BEHAVIOURS, CommandChoice
from tabletop_gm.core.entity import Controller as ControlledBy
from tabletop_gm.core.state import GameState
from tabletop_gm.ruleset.content import Ruleset

GM_AGENT = ControlledBy.GM_AGENT
"""The reserved controller name of a model-driven GM character (M3)."""
AGENT_NAMES = frozenset({GM_AGENT})
"""Controller names that are agents, not behaviours (ADR 0033)."""


class Waiting(Enum):
    """A controller's answer when it has no input yet (ADR 0032 amendment).

    An enum with one member, so `WAITING` is a typed singleton.
    """

    WAITING = "waiting"


WAITING: Final = Waiting.WAITING
"""The player controller has no input yet; the loop returns to wait."""

Choice = CommandChoice | Literal[Waiting.WAITING] | None
"""A controller's answer: a command, waiting, or nothing more."""


class Controller(Protocol):
    """Chooses a character's next command."""

    @property
    def decided_by(self) -> str | None:
        """The name recorded with the choices, e.g. a behaviour's name."""
        ...

    def choose(self, state: GameState, actor: str) -> Choice:
        """Returns the actor's next command, `WAITING`, or None.

        None means nothing more: a GM character's turn ends; for a player,
        the mode decides (`player_turn`, ADR 0032 amendment). Only player
        controllers answer `WAITING`.

        Args:
            state: The state.
            actor: The character whose turn it is.
        """
        ...


class BehaviourController:
    """Answers for a GM character with a registered behaviour."""

    def __init__(self, behaviour: str, ruleset: Ruleset) -> None:
        """Builds the controller.

        Args:
            behaviour: The registered behaviour's name.
            ruleset: Passed to the behaviour, e.g. for the default reach.

        Raises:
            ValueError: If no behaviour has that name.
        """
        if behaviour not in BEHAVIOURS:
            raise ValueError(
                f"behaviour '{behaviour}' is not registered "
                f"{BEHAVIOURS.names()}"
            )
        self._behaviour = behaviour
        self._ruleset = ruleset

    @property
    def decided_by(self) -> str:
        """The behaviour's name, recorded with each choice (ADR 0025)."""
        return self._behaviour

    def choose(self, state: GameState, actor: str) -> CommandChoice | None:
        """Asks the behaviour for the actor's next command.

        Args:
            state: The state.
            actor: The character whose turn it is.

        Returns:
            The behaviour's choice, or None to end the turn.
        """
        chosen = BEHAVIOURS.get(self._behaviour)
        return chosen(state, actor, self._ruleset)


def behaviour_controllers(
    state: GameState, ruleset: Ruleset
) -> Mapping[str, Controller]:
    """Returns a controller for each character naming a behaviour.

    Design: `controller` may also name an agent (M3) or the player, which
    this cannot tell from a typo; a character nobody answers for is
    reported by the loop when its turn comes (ADR 0032).

    Args:
        state: The state.
        ruleset: Passed to the behaviours.

    Returns:
        Controllers by character id.
    """
    return {
        entity.id: BehaviourController(entity.controller, ruleset)
        for entity in sorted(state.entities.values(), key=lambda e: e.id)
        if entity.controller is not None and entity.controller in BEHAVIOURS
    }
