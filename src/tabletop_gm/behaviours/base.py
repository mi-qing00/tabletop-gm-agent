"""The behaviour interface and registry."""

from collections.abc import Callable, Mapping

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.registry import Registry
from tabletop_gm.core.state import GameState


class Choice(BaseModel):
    """The command a behaviour picks, with its arguments.

    Attributes:
        command: The command's name, e.g. "attack".
        args: Its arguments besides the actor, e.g. {"target": "pc.x"}.
    """

    model_config = ConfigDict(frozen=True)

    command: str
    args: Mapping[str, str] = Field(default_factory=dict[str, str])


Behaviour = Callable[[GameState, str], Choice | None]
"""Given the state and a creature's id, its next command, or None to stop."""

BEHAVIOURS: Registry[Behaviour] = Registry("behaviour")
behaviour = BEHAVIOURS.register
