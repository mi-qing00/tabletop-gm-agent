"""The behaviour interface and registry."""

from collections.abc import Callable, Mapping

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.registry import Registry
from tabletop_gm.core.state import GameState


class Choice(BaseModel):
    """The authored action a behaviour picks, with its arguments.

    Attributes:
        action: The action's name, e.g. "attack".
        args: Its arguments besides the actor, e.g. {"target": "pc.x"}.
    """

    model_config = ConfigDict(frozen=True)

    action: str
    args: Mapping[str, str] = Field(default_factory=dict[str, str])


Behaviour = Callable[[GameState, str], Choice | None]
"""Given the state and a creature's id, its next action, or None to stop."""

BEHAVIOURS: Registry[Behaviour] = Registry("behaviour")
behaviour = BEHAVIOURS.register
