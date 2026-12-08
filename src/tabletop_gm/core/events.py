"""Events: the log is the source of truth.

State can be rebuilt by replaying events (ADR 0005).
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Versions(BaseModel):
    """Versions stamped on every event.

    Behaviour changes can then be traced to the content or prompt that changed.
    """

    model_config = ConfigDict(frozen=True)

    ruleset: str = "unknown"
    world: str = "unknown"
    prompts: str = "none"


class Event(BaseModel):
    """One logged change.

    Design: ids are one sequence across the whole game, and where an event
    sits in the turn structure is in its fields, so ids stay stable when
    turn structure changes (ADR 0030).

    Attributes:
        id: Unique and increasing across the game, for example "e42".
        command: Id of the command that recorded it, for example "c7";
            None for events outside a command.
        round: The round it happened in; None until turns exist in every
            mode (ADR 0032).
        turn_of: Whose turn it was; None until turns exist in every mode.
        actor: Who was acting, if anyone.
        type: For example "effect.damage", "ruling", "narration".
        data: The structured payload.
        caused_by: Id of the event this one follows from.
        rolls: Dice rolled for this event.
        versions: Versions in force when it happened.
        message: Id of the player message whose handling recorded it, for
            example "m3"; None outside a message (ADR 0040).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    command: str | None = None
    round: int | None = None
    turn_of: str | None = None
    actor: str | None = None
    # Design: `type`, as for entities (ADR 0030).
    type: str
    # Any: payloads differ by event type and are only ever serialised.
    data: dict[str, Any] = Field(default_factory=dict[str, Any])
    caused_by: str | None = None
    rolls: list[int] = Field(default_factory=list[int])
    versions: Versions = Field(default_factory=Versions)
    message: str | None = None
