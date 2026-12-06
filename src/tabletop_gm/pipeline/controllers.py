"""Controllers: who answers for a character on its turn (ADR 0032).

Design: the engine runs commands but never decides who chooses them; a
controller does. Players, scripted behaviours (ADR 0025) and, from M3,
models are interchangeable behind one protocol.
"""

from collections.abc import Mapping
from typing import Protocol

from tabletop_gm.behaviours import BEHAVIOURS, CommandChoice
from tabletop_gm.core.entity import Controller as ControlledBy
from tabletop_gm.core.state import GameState
from tabletop_gm.ruleset.content import Ruleset


class Controller(Protocol):
    """Chooses a character's next command."""

    @property
    def decided_by(self) -> str | None:
        """The name recorded with the choices, e.g. a behaviour's name."""
        ...

    def choose(self, state: GameState, actor: str) -> CommandChoice | None:
        """Returns the actor's next command, or None to end its turn.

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
    """Returns a controller for every GM character that names a behaviour.

    Args:
        state: The state.
        ruleset: Passed to the behaviours.

    Returns:
        Controllers by character id.

    Raises:
        ValueError: If a character names a behaviour that is not
            registered; the message names the character.
    """
    found: dict[str, Controller] = {}
    for entity in sorted(state.entities.values(), key=lambda e: e.id):
        if entity.controller != ControlledBy.GM or entity.behaviour is None:
            continue
        try:
            found[entity.id] = BehaviourController(entity.behaviour, ruleset)
        except ValueError as error:
            raise ValueError(f"{entity.id}: {error}") from None
    return found
