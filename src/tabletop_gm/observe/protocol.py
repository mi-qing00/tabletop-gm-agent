"""The console protocol's frames, version 1 (ADR 0040).

`docs/console/protocol.md` is the specification; these models are its
code, and the JSON Schema and the console's TypeScript types are generated
from them. A frame model holds the payload; `Envelope` wraps it with its
type, `seq` and message id.
"""

from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

PROTOCOL_VERSION = 1
"""Bumped when a change would make an existing console misread a frame."""

Square = tuple[int, int]
"""`[x, y]` in feet from the location's corner."""

# Any: payloads carry the engine's own serialisations (state, events,
# resolutions), whose shapes their own models define.
Json = dict[str, Any]


class Frame(BaseModel):
    """A frame's payload; `TYPE` is the envelope's `type`."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    TYPE: ClassVar[str]


class Hello(Frame):
    """The session's identity: `seq` 1 and a trace file's first line.

    Attributes:
        protocol: The protocol version.
        session: The session id.
        versions: `ruleset`, `world`, `prompts`, as events carry them.
        git_commit: The commit the session ran from; None if unknown.
        player: The player character's entity id.
        style: The narration style; None before one is chosen.
        started_at: The session's start time.
    """

    TYPE: ClassVar[str] = "hello"

    protocol: int = PROTOCOL_VERSION
    session: str
    versions: dict[str, str]
    git_commit: str | None
    player: str
    style: str | None
    started_at: str


class CoverSquare(BaseModel):
    """The cover label on one square.

    Attributes:
        square: The square.
        cover: `half` or `three_quarters`.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    square: Square
    cover: str


class Location(Frame):
    """A location's grid, sent on entering it and when it changes.

    Attributes:
        location: The location's entity id.
        bounds: `[x, y, width, depth]` in feet.
        floor: Every square inside the location; the rest is wall.
        movement_blocked: Floor squares a feature blocks movement on.
        sight_blocked: Floor squares a feature blocks sight on.
        cover: The cover on each covered square.
    """

    TYPE: ClassVar[str] = "location"

    location: str
    bounds: tuple[int, int, int, int]
    floor: list[Square]
    movement_blocked: list[Square]
    sight_blocked: list[Square]
    cover: list[CoverSquare]


Call = Literal["begin", "execute", "end_turn"]
"""Which engine entry point ran."""


class CommandResultFrame(Frame):
    """One call into the engine, with its full snapshot.

    Attributes:
        call: `begin`, `execute` or `end_turn`.
        command_id: The events' command id; None on a refusal and for
            `begin`.
        actor: Who acted; None for `begin` and `end_turn`.
        command: The command's name, for `execute`.
        args: Its arguments, for `execute`.
        decided_by: The behaviour that chose it, if one did.
        refusal: `reason`, `message`, `constraint`, `details`, if refused.
        events: Every event, as `core/events.py` serialises it.
        resolutions: Every resolution with its working.
        reactions: The scripted reactions played after it, each with
            these fields except `state` and `reactions`.
        turn: Whose turn it is now, as `TurnView`.
        state: The snapshot after the call and its reactions.
    """

    TYPE: ClassVar[str] = "command_result"

    call: Call
    command_id: str | None = None
    actor: str | None = None
    command: str | None = None
    args: dict[str, str] = Field(default_factory=dict[str, str])
    decided_by: str | None = None
    refusal: Json | None = None
    events: list[Json] = Field(default_factory=list[Json])
    resolutions: list[Json] = Field(default_factory=list[Json])
    reactions: list[Json] = Field(default_factory=list[Json])
    turn: Json | None = None
    state: Json


class Envelope(BaseModel):
    """What travels: a frame's payload with its type, `seq` and message.

    Attributes:
        type: The frame's type.
        seq: 1, 2, 3, ... per session, no gaps.
        message_id: The player message the frame belongs to; None outside
            a message.
        payload: The frame's fields.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    type: str
    seq: int
    message_id: str | None = None
    payload: Json
