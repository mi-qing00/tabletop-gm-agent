"""The one interface every model call goes through (a "port").

The real adapter (Zhipu glm) and the test fake both implement it, so most tests need no API key.
Timeouts, retries and the per-turn call budget belong in the adapter, in one place.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Message:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass(frozen=True)
class Reply:
    text: str
    model: str
    prompt_chars: int


class ModelClient(Protocol):
    def reply(self, messages: Sequence[Message], *, role: str) -> Reply: ...


@dataclass
class FakeModel:
    """Returns scripted replies in order and records what each role was sent."""

    script: list[str]
    sent: list[tuple[str, list[Message]]] = field(default_factory=list[tuple[str, list[Message]]])

    def reply(self, messages: Sequence[Message], *, role: str) -> Reply:
        if not self.script:
            raise AssertionError(f"FakeModel ran out of scripted replies (role {role})")
        self.sent.append((role, list(messages)))
        chars = sum(len(m.content) for m in messages)
        return Reply(text=self.script.pop(0), model="fake", prompt_chars=chars)
