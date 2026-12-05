"""The one base class every agent role uses.

Design: roles differ in what they see and return, not in how they call the
model, so build, call, parse, validate and retry exist once here; a role
supplies data and optional hooks (ADR 0013).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from pydantic import BaseModel

from tabletop_gm.agents.blocks import BLOCKS, BlockRenderer, StateView
from tabletop_gm.agents.model import Message, ModelClient
from tabletop_gm.agents.prompt import (
    BlockToggle,
    Prompt,
    PromptConfig,
    build_prompt,
)
from tabletop_gm.agents.reply import ParseError, parse_reply
from tabletop_gm.core.registry import Registry

MAX_ATTEMPTS = 2
"""One call, then one retry with the error appended."""

RETRY_MESSAGE = (
    "Your reply could not be used: {error}\n"
    "Reply again with only the corrected JSON object."
)


@dataclass(frozen=True)
class CallRecord:
    """What one agent run sent and how it went, for traces and evals.

    Attributes:
        role: The agent role.
        prompt_hash: sha256 of the final prompt.
        blocks_on: Blocks whose text was in the prompt.
        prompt_chars: The prompt's size.
        attempts: Model calls made, 1 or 2.
    """

    role: str
    prompt_hash: str
    blocks_on: tuple[str, ...]
    prompt_chars: int
    attempts: int


@dataclass(frozen=True)
class AgentRun[O: BaseModel]:
    """An agent's output and the record of the call that produced it.

    Attributes:
        output: The parsed, validated output.
        record: How the call went.
    """

    output: O
    record: CallRecord


class AgentFailed(RuntimeError):
    """Every attempt gave an unusable reply.

    Attributes:
        record: How the call went.
        error: Why the last reply was rejected.
    """

    def __init__(self, record: CallRecord, error: str) -> None:
        """Creates the error.

        Args:
            record: How the call went.
            error: Why the last reply was rejected.
        """
        super().__init__(
            f"{record.role} failed after {record.attempts} attempts: {error}"
        )
        self.record = record
        self.error = error


class Agent[O: BaseModel]:
    """Builds a prompt, calls the model, parses, validates and retries once.

    Subclasses set `role` and `schema`, and may override `validate`.

    Attributes:
        role: The role's name, e.g. "interpreter".
        schema: The model the reply is parsed into.
    """

    role: ClassVar[str]
    schema: type[O]

    def __init__(
        self,
        model: ModelClient,
        config: PromptConfig,
        blocks: Registry[BlockRenderer] = BLOCKS,
    ) -> None:
        """Creates the agent.

        Args:
            model: The model port.
            config: The role's prompt config.
            blocks: Block renderers; the shared registry by default.
        """
        self.model = model
        self.config = config
        self.blocks = blocks

    def validate(self, output: O, view: StateView) -> str | None:
        """Checks a parsed output against the view; a hook for roles.

        Args:
            output: The parsed output.
            view: The view the prompt was built from.

        Returns:
            Why the output is unusable, or None if it is fine.
        """
        return None

    def run(
        self,
        view: StateView,
        overrides: Mapping[str, BlockToggle] | None = None,
    ) -> AgentRun[O]:
        """Runs the role once.

        Args:
            view: The state view for this role.
            overrides: Block toggles that beat prompt.yaml, e.g. from evals.

        Returns:
            The output and the call record.

        Raises:
            AgentFailed: If both attempts give an unusable reply.
        """
        prompt = build_prompt(self.config, view, overrides, self.blocks)
        messages = [Message(role="user", content=prompt.text)]
        error = ""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            reply = self.model.reply(messages, role=self.role)
            parsed = parse_reply(reply.text, self.schema)
            if isinstance(parsed, ParseError):
                error = parsed.message
            else:
                rejected = self.validate(parsed, view)
                if rejected is None:
                    record = self._record(prompt, attempt)
                    return AgentRun(output=parsed, record=record)
                error = rejected
            messages = [
                *messages,
                Message(role="assistant", content=reply.text),
                Message(role="user", content=RETRY_MESSAGE.format(error=error)),
            ]
        raise AgentFailed(self._record(prompt, MAX_ATTEMPTS), error)

    def _record(self, prompt: Prompt, attempts: int) -> CallRecord:
        return CallRecord(
            role=self.role,
            prompt_hash=prompt.sha256,
            blocks_on=prompt.blocks_on,
            prompt_chars=prompt.size,
            attempts=attempts,
        )
