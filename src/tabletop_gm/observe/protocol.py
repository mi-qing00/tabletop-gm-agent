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


class MessageInput(BaseModel):
    """What arrived to start a message.

    Attributes:
        kind: `message` (typed words) or `command` (a developer command).
        text: The words, for a message.
        command: The command's name, for a command.
        args: Its arguments as author ids, for a command.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["message", "command"]
    text: str | None = None
    command: str | None = None
    args: dict[str, str] | None = None


class MessageStarted(Frame):
    """Always a message's first frame.

    Attributes:
        input: What arrived.
        message_id: The message's id; it goes into the envelope, not the
            payload, and every frame up to `message_done` carries it.
    """

    TYPE: ClassVar[str] = "message_started"

    input: MessageInput
    message_id: str = Field(exclude=True)


RunType = Literal["chain", "llm", "tool"]
"""As in LangSmith: a message or workflow, an agent call, a command."""


class RunStarted(Frame):
    """A run has opened.

    Attributes:
        run_id: `uuid5(session id, run key)`.
        parent_run_id: The enclosing open run; None for a message's root.
        run_type: `chain`, `llm` or `tool`.
        name: `message`, `workflow`, the agent's role or a command's name.
        start: When it opened.
    """

    TYPE: ClassVar[str] = "run_started"

    run_id: str
    parent_run_id: str | None
    run_type: RunType
    name: str
    start: str


class Run(Frame):
    """A run, closed, with everything known at the end.

    Attributes:
        run_id: As in `run_started`.
        parent_run_id: As in `run_started`.
        run_type: As in `run_started`.
        name: As in `run_started`.
        start: As in `run_started`.
        end: When it closed.
        status: `error` when an exception closed it.
        langsmith_url: The run in LangSmith; None when tracing is off.
        data: By run type (see the protocol).
    """

    TYPE: ClassVar[str] = "run"

    run_id: str
    parent_run_id: str | None
    run_type: RunType
    name: str
    start: str
    end: str
    status: Literal["ok", "error"]
    langsmith_url: str | None = None
    data: Json = Field(default_factory=Json)


class Narration(Frame):
    """The narrator's text, in the fiction.

    Attributes:
        text: The narration.
        style: The style it was written in.
    """

    TYPE: ClassVar[str] = "narration"

    text: str
    style: str


AsideReason = Literal["clarify", "question", "meta", "unreadable"]
"""Why the GM spoke outside the fiction (ADR 0034)."""


class GmAside(Frame):
    """The GM speaking outside the fiction.

    Attributes:
        text: What the GM says.
        reason: `clarify`, `question`, `meta` or `unreadable`.
    """

    TYPE: ClassVar[str] = "gm_aside"

    text: str
    reason: AsideReason


StopReason = Literal["refused", "stopped_short", "mode_changed", "unmatched"]
"""Why a workflow's steps stopped before the last (ADR 0034)."""


class Stopped(BaseModel):
    """Why steps stopped early, and which were not run.

    Attributes:
        reason: `refused`, `stopped_short`, `mode_changed` or `unmatched`.
        steps_left: The steps not run, as the workflow described them.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    reason: StopReason
    steps_left: list[Json] = Field(default_factory=list[Json])


class MessageDone(Frame):
    """Always a message's last frame, exactly once.

    Attributes:
        turn: Whose turn it is now, as `TurnView`.
        player_turn: `new` or `continues` (ADR 0032 amendment).
        stopped: Why steps stopped early, if they did.
    """

    TYPE: ClassVar[str] = "message_done"

    turn: Json | None
    player_turn: Literal["new", "continues"]
    stopped: Stopped | None = None


class Perception(Frame):
    """The answer to `see_as`; for the inspector only, never an agent.

    Attributes:
        actor: The character.
        at: The `seq` of the `command_result` whose snapshot was used.
        here: The `Here` record, with the location id.
        entities: Each `Perceived`, with the entity id.
        known_facts: Each `Known`, with the ref.
        self_knowledge: Each `Own`, with the ref.
    """

    TYPE: ClassVar[str] = "perception"

    actor: str
    at: int
    here: Json | None
    entities: list[Json]
    known_facts: list[Json]
    self_knowledge: list[Json]


ErrorCode = Literal[
    "busy",
    "bad_frame",
    "not_available",
    "read_only",
    "unknown_actor",
    "unknown_seq",
    "agent_failed",
    "crash",
    "output_failed",
]
"""Every error a frame may report (the protocol's table)."""


class Error(Frame):
    """Something failed.

    Attributes:
        code: One of `ErrorCode`.
        text: A sentence for the developer.
    """

    TYPE: ClassVar[str] = "error"

    code: ErrorCode
    text: str


class Connected(Frame):
    """First on every connection; never in a trace file.

    Attributes:
        source: `live`, or `recording` with input closed.
        path: The trace file, for a recording.
        see_as: False when no perspective provider is registered.
    """

    TYPE: ClassVar[str] = "connected"

    source: Literal["live", "recording"]
    path: str | None = None
    see_as: bool


class PlayerCommand(Frame):
    """From the browser: one command for the player character.

    Attributes:
        command: The command's name.
        args: Its arguments besides the actor, as author ids.
    """

    TYPE: ClassVar[str] = "player_command"

    command: str
    args: dict[str, str] = Field(default_factory=dict[str, str])


class PlayerMessage(Frame):
    """From the browser: the player's words.

    Attributes:
        text: What the player typed.
    """

    TYPE: ClassVar[str] = "player_message"

    text: str


class SeeAs(Frame):
    """From the browser: one character's perspective at one point.

    Attributes:
        actor: The character's entity id.
        at: The `seq` of a `command_result`; None for the latest.
    """

    TYPE: ClassVar[str] = "see_as"

    actor: str
    at: int | None = None


SERVER_FRAMES: tuple[type[Frame], ...] = (
    Connected,
    Hello,
    Location,
    MessageStarted,
    CommandResultFrame,
    RunStarted,
    Run,
    Narration,
    GmAside,
    MessageDone,
    Perception,
    Error,
)
"""Every frame the server sends, in the protocol's order."""

BROWSER_FRAMES: tuple[type[Frame], ...] = (PlayerCommand, PlayerMessage, SeeAs)
"""Every frame the browser sends."""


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

    @classmethod
    def of(cls, frame: Frame, seq: int, message_id: str | None) -> "Envelope":
        """Wraps a frame.

        Args:
            frame: The payload.
            seq: Its number in the session.
            message_id: The message it belongs to, if any.

        Returns:
            The envelope.
        """
        return cls(
            type=frame.TYPE,
            seq=seq,
            message_id=message_id,
            payload=frame.model_dump(mode="json"),
        )
