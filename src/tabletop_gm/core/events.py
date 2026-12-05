"""The event log is the source of truth. State can be rebuilt by replaying events."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Versions(BaseModel):
    """Stamped on every event so behaviour changes can be traced to what changed."""

    model_config = ConfigDict(frozen=True)

    ruleset: str = "unknown"
    world: str = "unknown"
    prompts: str = "none"


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    turn: int
    kind: str  # e.g. "effect.damage", "ruling", "narration"
    data: dict[str, Any] = Field(default_factory=dict[str, Any])
    caused_by: str | None = None  # the event id this one follows from
    rolls: list[int] = Field(default_factory=list[int])
    versions: Versions = Field(default_factory=Versions)
