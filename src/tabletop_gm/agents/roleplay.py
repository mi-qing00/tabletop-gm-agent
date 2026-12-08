"""The roleplay agent: a model plays a `gm_agent` character (ADR 0033).

Design (ADR 0033, ADR 0035 amendment): on the character's turn the agent
reads a prose briefing from the character's own perspective, its persona
card and its menu, and fills a form: one command from its catalogue with
handles, or none, and an optional spoken line, kept verbatim for the
narrator. Its reply is checked like the interpreter's: one retry with the
error, then `AgentFailed`, which costs the character its turn and never
the player's message.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.agents.call import AgentFailed, Caller, call_role
from tabletop_gm.agents.choices import choice_problem, resolve_args
from tabletop_gm.agents.prompt import PromptConfig, build_prompt, load_prompt
from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.briefing.renderers import offered_commands
from tabletop_gm.briefing.sources import Sources
from tabletop_gm.core.entity import Controller
from tabletop_gm.core.state import GameState
from tabletop_gm.observe.protocol import Error

ROLEPLAY = "roleplay"
"""The role's name in `roles.yaml`."""
ADDRESSEES = ("to", "target")
"""Parameters naming whom a command is aimed at, for a line's `to`."""


class RoleplayReply(BaseModel):
    """The roleplay agent's form.

    Attributes:
        command: A command from its catalogue; None to do nothing.
        args: Each parameter but the actor: a handle or a fact handle.
        line: What the character says aloud, if anything, in its voice.
    """

    model_config = ConfigDict(extra="forbid")

    command: str | None = None
    args: dict[str, str] = Field(default_factory=dict[str, str])
    line: str | None = None


def check_reply(reply: RoleplayReply, sources: Sources) -> str | None:
    """Checks a reply against the character's briefing.

    Args:
        reply: The form as filled.
        sources: The briefing's sources.

    Returns:
        What is wrong, for the retry; None if it is usable.
    """
    if reply.command is None:
        if reply.args:
            return "arguments need a command"
        return None
    offered = {c.name: c for c in offered_commands(sources)}
    return choice_problem(sources, offered, reply.command, reply.args)


@dataclass(frozen=True)
class Spoken:
    """A line a character said, before it joins the transcript.

    Attributes:
        speaker: Who spoke, an entity id.
        words: What they said, verbatim.
        to: Whom they spoke to, an entity id, if anyone in particular.
    """

    speaker: str
    words: str
    to: str | None = None


@dataclass(frozen=True)
class Played:
    """What the character did on its turn.

    Attributes:
        choice: The command, resolved to author ids; None for nothing.
        line: What it said, if anything.
    """

    choice: CommandChoice | None
    line: Spoken | None


def play_turn(
    caller: Caller,
    sources: Sources,
    message_id: str | None = None,
    config: PromptConfig | None = None,
) -> Played:
    """Asks the roleplay agent what its character does now.

    Args:
        caller: The session's role caller.
        sources: The character's briefing sources, with its persona.
        message_id: The message it serves.
        config: The prompt; the version in `roles.yaml` if None.

    Returns:
        The checked command, resolved, and the line.

    Raises:
        AgentFailed: If both attempts were unusable.
    """
    version = caller.roles.role(ROLEPLAY).version
    config = config or load_prompt(ROLEPLAY, version)
    prompt = build_prompt(config, sources)
    reply = call_role(
        caller,
        ROLEPLAY,
        RoleplayReply,
        prompt.messages,
        message_id,
        check=lambda r: check_reply(r, sources),
        over_budget=prompt.over_budget,
    )
    choice = None
    to = None
    if reply.command is not None:
        command = sources.ruleset.commands[reply.command].command
        args = resolve_args(sources, command, reply.args)
        choice = CommandChoice(command=reply.command, args=args)
        to = next((args[p] for p in ADDRESSEES if p in args), None)
    line = None
    if reply.line and reply.line.strip():
        line = Spoken(sources.actor, reply.line.strip(), to)
    return Played(choice, line)


Brief = Callable[[GameState, str], Sources]
"""Builds a character's briefing sources from the state now."""


@dataclass
class RoleplayController:
    """Answers for every `gm_agent` character during one message.

    It asks the model once per turn: the next time the loop asks for the
    same turn it answers None, which ends the turn (ADR 0032). The loop
    does not ask again after a refusal, so the workflow calls `refused`.

    Attributes:
        caller: The session's role caller.
        brief: Builds a character's briefing sources.
        message_id: The message being handled.
        lines: Every line spoken this message, in order.
        answered: Characters whose current turn has had its answer.
    """

    caller: Caller
    brief: Brief
    message_id: str | None = None
    lines: list[Spoken] = field(default_factory=list[Spoken])
    answered: set[str] = field(default_factory=set[str])
    decided_by: str = Controller.GM_AGENT

    def choose(self, state: GameState, actor: str) -> CommandChoice | None:
        """The character's command this turn, once; then None.

        An agent that fails twice is reported as an `agent_failed` error
        and the character does nothing (hook 8): the player's message
        goes on.

        Args:
            state: The state now.
            actor: The GM character whose turn it is.

        Returns:
            Its command, or None.
        """
        if actor in self.answered:
            self.answered.discard(actor)
            return None
        try:
            played = play_turn(
                self.caller, self.brief(state, actor), self.message_id
            )
        except AgentFailed as failed:
            self.caller.observer.emit(
                Error(
                    code="agent_failed",
                    text=f"{failed.role} for {actor} failed: {failed.reason}",
                )
            )
            return None
        if played.line is not None:
            self.lines.append(played.line)
        if played.choice is not None:
            self.answered.add(actor)
        return played.choice

    def refused(self, actor: str) -> None:
        """Ends a turn whose command was refused: the loop asks no more.

        Args:
            actor: The character whose command was refused.
        """
        self.answered.discard(actor)
