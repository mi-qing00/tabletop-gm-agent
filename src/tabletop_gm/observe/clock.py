"""The clock and session ids (ADR 0040, amending ADR 0006).

Design: run timings and a session id need the clock and randomness, which
the determinism rule allows only in `core/dice.py` and here. The game
layers cannot import `observe`, so the engine still cannot reach a clock.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

_UTC_SUFFIX = "+00:00"
"""How `isoformat` writes UTC; the protocol writes `Z` instead."""


def now() -> str:
    """Returns the time now in UTC, ISO 8601 with milliseconds.

    Returns:
        For example "2026-12-07T20:15:03.120Z".
    """
    stamp = datetime.now(UTC).isoformat(timespec="milliseconds")
    return stamp.removesuffix(_UTC_SUFFIX) + "Z"


def new_session_uuid() -> str:
    """Returns a new random session id.

    Returns:
        A UUID 4, as a string.
    """
    return str(uuid.uuid4())


class Clock(Protocol):
    """Where a session takes times and its id from; injectable in tests."""

    def now(self) -> str:
        """Returns the time now, as `now()` does."""
        ...

    def new_session_uuid(self) -> str:
        """Returns a new session id, as `new_session_uuid()` does."""
        ...


class SystemClock:
    """The real clock and random session ids."""

    def now(self) -> str:
        """Returns the time now.

        Returns:
            As `now()`.
        """
        return now()

    def new_session_uuid(self) -> str:
        """Returns a new random session id.

        Returns:
            As `new_session_uuid()`.
        """
        return new_session_uuid()


SYSTEM_CLOCK = SystemClock()
"""The clock a session uses unless another is injected."""


@dataclass(frozen=True)
class FixedClock:
    """A clock that always says the same time and session id.

    For tests and replays, so a session's files are byte-identical across
    runs.

    Attributes:
        time: What `now` returns.
        session: What `new_session_uuid` returns.
    """

    time: str
    session: str

    def now(self) -> str:
        """Returns the fixed time.

        Returns:
            `time`.
        """
        return self.time

    def new_session_uuid(self) -> str:
        """Returns the fixed session id.

        Returns:
            `session`.
        """
        return self.session
