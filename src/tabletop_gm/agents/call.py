"""Calling a role: the one place `reply_form` is called (ADR 0035, 0036).

`call_role` sends a role's messages, validates the form (one retry with
the error), writes the call log line and reports the call as an `llm` run
(ADR 0040, hook 4). A second failure is `AgentFailed`, which the pipeline
turns into an in-fiction failure, never a crash.
"""

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.agents.model import (
    FormClient,
    FormReply,
    Message,
    ModelUnavailable,
)
from tabletop_gm.agents.roles import Roles
from tabletop_gm.observe.clock import SYSTEM_CLOCK, Clock
from tabletop_gm.observe.observer import NullObserver, Observer

CALL_LOG = "calls.jsonl"
"""The call log's file name in a session's folder."""
MAX_ATTEMPTS = 2
"""One call, then one retry with the error."""
MS_PER_SECOND = 1000
NO_MESSAGE = "none"
"""Stands for the message id in call ids outside a message."""

INVALID_REPLY = "invalid_reply"
"""`AgentFailed` reason: both replies were unusable."""
MODEL_UNAVAILABLE = "model_unavailable"
"""`AgentFailed` reason: the provider failed, after its own retry."""

RETRY_MESSAGE = (
    "Your reply could not be used: {error}\n"
    "Call the function again with corrected arguments."
)


class AgentFailed(RuntimeError):
    """A role gave no usable reply (ADR 0035).

    Attributes:
        reason: `invalid_reply` or `model_unavailable`.
        role: The role.
        call_id: The call's id, as in the call log.
        error: What was wrong with the last attempt.
    """

    def __init__(self, reason: str, role: str, call_id: str, error: str):
        """Creates the error.

        Args:
            reason: `invalid_reply` or `model_unavailable`.
            role: The role.
            call_id: The call's id.
            error: What was wrong with the last attempt.
        """
        super().__init__(f"{role} call {call_id} failed ({reason}): {error}")
        self.reason = reason
        self.role = role
        self.call_id = call_id
        self.error = error


class CallLine(BaseModel):
    """One call log line (ADR 0036).

    Attributes:
        call_id: The call's id, `<message id>/agent<n>`.
        message_id: The player message it served.
        role: The role.
        prompt_version: The instruction blocks' version.
        provider: The provider's name.
        model: The model that answered.
        briefing_hash: sha256 of the user message (the briefing and
            input), so a replay can tell when its prompt changed.
        replies: Each attempt's raw arguments, in order.
        valid: Whether the last attempt was usable.
        error: Why the last attempt was not, if it was not.
        failure: The `AgentFailed` reason, if the call failed.
        attempts: Model calls made.
        latency_ms: Time from first request to last reply.
        tokens_in: Prompt tokens over all attempts.
        tokens_out: Reply tokens over all attempts.
        prompt: The first attempt's messages; only with `log_prompts`.
        over_budget: Briefing blocks over their budget (ADR 0035).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    call_id: str
    message_id: str | None
    role: str
    prompt_version: str
    provider: str
    model: str
    briefing_hash: str
    replies: list[str]
    valid: bool
    error: str | None = None
    failure: str | None = None
    attempts: int
    latency_ms: int
    tokens_in: int
    tokens_out: int
    prompt: list[dict[str, str]] | None = None
    over_budget: list[str] = Field(default_factory=list[str])


@dataclass
class CallLog:
    """A session's call log, one line per call.

    Attributes:
        path: The file; None keeps lines in memory only.
        log_prompts: Whether lines include the prompt (ADR 0040).
        lines: Every line written, in order.
    """

    path: Path | None = None
    log_prompts: bool = False
    lines: list[CallLine] = field(default_factory=list[CallLine])

    @classmethod
    def read(cls, path: Path) -> list[CallLine]:
        """Reads a saved call log.

        Args:
            path: The file.

        Returns:
            Its lines, in order.
        """
        text = path.read_text(encoding="utf-8")
        return [CallLine.model_validate_json(t) for t in text.splitlines()]

    def write(self, line: CallLine) -> None:
        """Appends a line.

        Args:
            line: The call's line.
        """
        self.lines.append(line)
        if self.path is not None:
            with self.path.open("a", encoding="utf-8") as log:
                log.write(line.model_dump_json() + "\n")


def briefing_hash(messages: Sequence[Message]) -> str:
    """Hashes what changes per call: the user messages.

    Args:
        messages: The call's messages.

    Returns:
        sha256 of the user messages' text.
    """
    text = "\n".join(m.content for m in messages if m.role == "user")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


Check = Callable[[Any], str | None]
"""Checks a parsed form against its briefing: why it is unusable, or None."""


@dataclass
class Caller:
    """What every role call in a session shares.

    Attributes:
        roles: The roles file.
        clients: A client per provider name.
        log: The call log.
        observer: Where runs go.
        clock: Where latencies come from.
        calls: Calls made so far per message, for call ids.
    """

    roles: Roles
    clients: Mapping[str, FormClient]
    log: CallLog = field(default_factory=CallLog)
    observer: Observer = field(default_factory=NullObserver)
    clock: Clock = SYSTEM_CLOCK
    calls: dict[str, int] = field(default_factory=dict[str, int])

    def next_call_id(self, message_id: str | None) -> str:
        """Numbers a call within its message.

        Args:
            message_id: The message the call serves, if any.

        Returns:
            `<message id>/agent<n>`, n from 1 per message.
        """
        key = message_id or NO_MESSAGE
        self.calls[key] = self.calls.get(key, 0) + 1
        return f"{key}/agent{self.calls[key]}"


def call_role[M: BaseModel](
    caller: Caller,
    role: str,
    form: type[M],
    messages: Sequence[Message],
    message_id: str | None = None,
    check: Callable[[M], str | None] | None = None,
    over_budget: Sequence[str] = (),
) -> M:
    """Calls a role for a form, validates it and logs the call.

    Hook 4 (ADR 0040): the call is one `llm` run; retries stay inside it
    and count as attempts.

    Args:
        caller: The session's roles, clients, log and observer.
        role: The role's name.
        form: The role's output model.
        messages: The system message and the user message.
        message_id: The player message the call serves.
        check: Checks the parsed form against the briefing, for example
            that every handle is one the briefing gave.
        over_budget: Briefing blocks over budget, for the call log.

    Returns:
        The validated form.

    Raises:
        AgentFailed: If both attempts were unusable, or the provider
            failed.
    """
    settings = caller.roles.role(role)
    client = caller.clients[settings.provider]
    call_id = caller.next_call_id(message_id)
    attempt = _Attempts(list(messages))
    with caller.observer.run("llm", role, call_id) as run:
        start = caller.clock.monotonic()
        result: M | None = None
        failure: str | None = None
        while result is None and attempt.count < MAX_ATTEMPTS:
            try:
                reply = client.reply_form(
                    attempt.messages, form, settings.sampling
                )
            except ModelUnavailable as error:
                attempt.error = str(error)
                failure = MODEL_UNAVAILABLE
                break
            result = attempt.take(reply, check)
        if result is None and failure is None:
            failure = INVALID_REPLY
        latency = round((caller.clock.monotonic() - start) * MS_PER_SECOND)
        line = CallLine(
            call_id=call_id,
            message_id=message_id,
            role=role,
            prompt_version=settings.version,
            provider=settings.provider,
            model=attempt.model or settings.model,
            briefing_hash=briefing_hash(messages),
            replies=attempt.replies,
            valid=result is not None,
            error=attempt.error if result is None else None,
            failure=failure,
            attempts=attempt.count,
            latency_ms=latency,
            tokens_in=attempt.tokens_in,
            tokens_out=attempt.tokens_out,
            prompt=(
                [m.as_dict() for m in messages]
                if caller.log.log_prompts
                else None
            ),
            over_budget=list(over_budget),
        )
        caller.log.write(line)
        run.set(
            data=line.model_dump(
                include={
                    "role",
                    "prompt_version",
                    "provider",
                    "model",
                    "tokens_in",
                    "tokens_out",
                    "latency_ms",
                    "attempts",
                    "valid",
                    "call_id",
                }
            ),
            inputs=[m.as_dict() for m in messages],
            outputs=None if result is None else result.model_dump(),
        )
        if result is None:
            raise AgentFailed(
                failure or INVALID_REPLY, role, call_id, attempt.error or ""
            )
        return result


@dataclass
class _Attempts:
    """What the attempts of one call have gathered."""

    messages: list[Message]
    count: int = 0
    replies: list[str] = field(default_factory=list[str])
    error: str | None = None
    model: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0

    def take[M: BaseModel](
        self,
        reply: FormReply[M],
        check: Callable[[M], str | None] | None,
    ) -> M | None:
        """Records one reply; returns its form if usable.

        An unusable reply adds itself and the error to the messages, for
        the retry.
        """
        self.count += 1
        self.replies.append(reply.raw)
        self.model = reply.model
        self.tokens_in += reply.tokens_in
        self.tokens_out += reply.tokens_out
        error = reply.error
        if reply.form is not None and check is not None:
            error = check(reply.form)
        if reply.form is not None and error is None:
            self.error = None
            return reply.form
        self.error = error
        self.messages += [
            Message(role="assistant", content=reply.raw),
            Message(role="user", content=RETRY_MESSAGE.format(error=error)),
        ]
        return None
