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
    """One thing that happened in a step.

    Attributes:
        id: Unique id: step and index, for example "s3.e0".
        step: The step the event happened in.
        kind: For example "effect.damage", "ruling", "narration".
        data: The structured payload.
        caused_by: Id of the event this one follows from.
        rolls: Dice rolled for this event.
        versions: Versions in force when it happened.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    step: int
    kind: str
    # Any: payloads differ by event kind and are only ever serialised.
    data: dict[str, Any] = Field(default_factory=dict[str, Any])
    caused_by: str | None = None
    rolls: list[int] = Field(default_factory=list[int])
    versions: Versions = Field(default_factory=Versions)
