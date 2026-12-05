"""The one interface every model call goes through (a "port").

The real adapter (Zhipu glm) and the test fake both implement it, so most
tests need no API key. Timeouts, retries and the per-turn call budget belong
in the adapter, in one place (ADR 0010).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Message:
    """One chat message.

    Attributes:
        role: "system", "user" or "assistant".
        content: The message text.
    """

    role: str
    content: str


@dataclass(frozen=True)
class Reply:
    """A model's reply.

    Attributes:
        text: The reply text.
        model: Name of the model that answered.
        prompt_chars: Size of the prompt that was sent.
    """

    text: str
    model: str
    prompt_chars: int


class ModelClient(Protocol):
    """Anything that can answer a list of messages for an agent role."""

    def reply(self, messages: Sequence[Message], *, role: str) -> Reply:
        """Sends messages to the model and returns its reply.

        Args:
            messages: The conversation so far.
            role: The agent role making the call, for tracing and budgets.

        Returns:
            The model's reply.
        """
        ...


@dataclass
class FakeModel:
    """Returns scripted replies in order and records what each role was sent.

    Attributes:
        script: Replies still to give, in order.
        sent: Each call's role and messages.
    """

    script: list[str]
    sent: list[tuple[str, list[Message]]] = field(
        default_factory=list[tuple[str, list[Message]]]
    )

    def reply(self, messages: Sequence[Message], *, role: str) -> Reply:
        """Returns the next scripted reply.

        Args:
            messages: The conversation so far; recorded in `sent`.
            role: The agent role making the call.

        Returns:
            The next scripted reply.

        Raises:
            AssertionError: If the script has run out.
        """
        if not self.script:
            raise AssertionError(
                f"FakeModel ran out of scripted replies (role {role})"
            )
        self.sent.append((role, list(messages)))
        chars = sum(len(m.content) for m in messages)
        return Reply(text=self.script.pop(0), model="fake", prompt_chars=chars)
