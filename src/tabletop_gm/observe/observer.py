"""The observer: where every frame and run of a session goes (ADR 0040).

Design: the pipeline and agents report through one small interface, so
tracing never shapes game code, and `NullObserver` makes it free when
nobody watches (ADR 0039, ADR 0040).
"""

from collections.abc import Generator, Mapping
from contextlib import AbstractContextManager, contextmanager
from typing import Any, Literal, Protocol

from tabletop_gm.observe.protocol import Frame

RunType = Literal["chain", "llm", "tool"]
"""As in LangSmith: a message or workflow, an agent call, a command."""

NULL_SEQ = 0
"""What `NullObserver.emit` returns: no frame was numbered."""


class OpenRun(Protocol):
    """A run while it is open; adds to what it reports when it closes."""

    def set(
        self,
        *,
        data: Mapping[str, Any] | None = None,
        inputs: Any = None,
        outputs: Any = None,
    ) -> None:
        """Adds to the run.

        Args:
            data: Goes into the closing `run` frame.
            inputs: An agent call's messages; LangSmith only.
            outputs: An agent call's parsed reply; LangSmith only.
        """
        ...


class Observer(Protocol):
    """Receives a session's frames and runs."""

    def run(
        self,
        run_type: RunType,
        name: str,
        key: str,
        data: Mapping[str, Any] | None = None,
    ) -> AbstractContextManager[OpenRun]:
        """Opens a run for the `with` block; closes it on exit.

        Args:
            run_type: `chain`, `llm` or `tool`.
            name: `message`, `workflow`, a role or a command's name.
            key: Unique in the session; the run id is made from it.
            data: Known when it opens; more may be set while open.

        Returns:
            A context manager giving the open run.
        """
        ...

    def emit(self, frame: Frame) -> int:
        """Sends one frame.

        Args:
            frame: The frame's payload.

        Returns:
            The frame's `seq`.
        """
        ...


class _NullRun:
    def set(
        self,
        *,
        data: Mapping[str, Any] | None = None,
        inputs: Any = None,
        outputs: Any = None,
    ) -> None:
        del data, inputs, outputs


class NullObserver:
    """Drops everything; the default when nobody watches."""

    @contextmanager
    def run(
        self,
        run_type: RunType,
        name: str,
        key: str,
        data: Mapping[str, Any] | None = None,
    ) -> Generator[OpenRun]:
        """Opens nothing.

        Args:
            run_type: Ignored.
            name: Ignored.
            key: Ignored.
            data: Ignored.

        Yields:
            A run that ignores what it is given.
        """
        del run_type, name, key, data
        yield _NullRun()

    def emit(self, frame: Frame) -> int:
        """Drops the frame.

        Args:
            frame: Ignored.

        Returns:
            `NULL_SEQ`.
        """
        del frame
        return NULL_SEQ
