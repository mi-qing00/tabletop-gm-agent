"""The observer: where every frame and run of a session goes (ADR 0040).

Design: the pipeline and agents report through one small interface, so
tracing never shapes game code, and `NullObserver` makes it free when
nobody watches (ADR 0039, ADR 0040).
"""

import logging
import uuid
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field, replace
from typing import Any, Protocol

from tabletop_gm.observe.clock import SYSTEM_CLOCK, Clock
from tabletop_gm.observe.protocol import (
    Envelope,
    Error,
    Frame,
    Hello,
    MessageDone,
    MessageStarted,
    Run,
    RunStarted,
    RunType,
)

_LOG = logging.getLogger(__name__)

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


@dataclass(frozen=True)
class RunIO:
    """What an open run was given for LangSmith only.

    Attributes:
        inputs: An agent call's messages, set while the run was open.
        outputs: An agent call's parsed reply.
    """

    inputs: Any = None
    outputs: Any = None


class Output(Protocol):
    """Where `Fanout` sends envelopes: a trace file, a live stream, LangSmith.

    Attributes:
        name: Names the output in an `output_failed` error.
    """

    name: str

    def write(self, envelope: Envelope) -> None:
        """Receives every envelope, run frames included.

        Args:
            envelope: The numbered frame.
        """
        ...

    def run_opened(self, envelope: Envelope, inputs: Any) -> None:
        """Receives a `run_started` envelope, after `write`.

        Args:
            envelope: The `run_started` envelope.
            inputs: The data the run opened with.
        """
        ...

    def run_closed(self, envelope: Envelope, io: RunIO) -> None:
        """Receives a `run` envelope, after `write`.

        Args:
            envelope: The `run` envelope.
            io: The inputs and outputs set while the run was open; they
                arrive at the close because an agent call sets its
                messages after its run opens.
        """
        ...


ERROR_STATUS = "error"
OK_STATUS = "ok"


@dataclass
class _OpenRun:
    """A run `Fanout` has open."""

    started: RunStarted
    data: dict[str, Any] = field(default_factory=dict[str, Any])
    io: RunIO = field(default_factory=RunIO)

    def set(
        self,
        *,
        data: Mapping[str, Any] | None = None,
        inputs: Any = None,
        outputs: Any = None,
    ) -> None:
        if data is not None:
            self.data.update(data)
        if inputs is not None:
            self.io = replace(self.io, inputs=inputs)
        if outputs is not None:
            self.io = replace(self.io, outputs=outputs)


class NoSession(RuntimeError):
    """A run opened before the session id was known."""


class Fanout:
    """Numbers frames, tracks messages and runs, and feeds every output.

    Design: the one place frames are numbered, so the trace file and the
    live stream always agree; an output that raises is switched off with
    one `output_failed` error, because telemetry never breaks play
    (ADR 0040).

    Attributes:
        session: The session id, a UUID; run ids are made from it. Taken
            from the `hello` frame when not given, since a session makes
            its id after its observer exists.
        outputs: The outputs still running.
        clock: Where run times come from.
        langsmith_prefix: Prepended to a run id to give its LangSmith URL;
            None when tracing is off.
    """

    def __init__(
        self,
        outputs: Sequence[Output],
        clock: Clock = SYSTEM_CLOCK,
        langsmith_prefix: str | None = None,
        session: str | None = None,
    ) -> None:
        """Creates the fanout.

        Args:
            outputs: Where envelopes go, in order.
            clock: Where run times come from.
            langsmith_prefix: The LangSmith project's run URL prefix.
            session: The session id; None to take it from `hello`.
        """
        self.session = session
        self.outputs = list(outputs)
        self.clock = clock
        self.langsmith_prefix = langsmith_prefix
        self._seq = 0
        self._message: str | None = None
        self._runs: list[_OpenRun] = []

    def run_id(self, key: str) -> str:
        """Returns the run id of a run key in this session.

        Args:
            key: The run key.

        Returns:
            `uuid5(session id, key)`, as a string.

        Raises:
            NoSession: If no `hello` has given the session id yet.
        """
        if self.session is None:
            raise NoSession(f"run {key!r} opened before the hello frame")
        return str(uuid.uuid5(uuid.UUID(self.session), key))

    def emit(self, frame: Frame) -> int:
        """Numbers a frame and sends it to every output.

        Args:
            frame: The payload.

        Returns:
            Its `seq`.
        """
        if isinstance(frame, Hello) and self.session is None:
            self.session = frame.session
        if isinstance(frame, MessageStarted):
            self._message = frame.message_id
        envelope = self._envelope(frame)
        if isinstance(frame, MessageDone):
            self._message = None
        self._send(envelope, lambda output: output.write(envelope))
        return envelope.seq

    @contextmanager
    def run(
        self,
        run_type: RunType,
        name: str,
        key: str,
        data: Mapping[str, Any] | None = None,
    ) -> Generator[OpenRun]:
        """Opens a run: `run_started` now, `run` when the block exits.

        Args:
            run_type: `chain`, `llm` or `tool`.
            name: The run's name.
            key: The run key; the id is `uuid5(session id, key)`.
            data: Known when it opens; also passed as LangSmith inputs.

        Yields:
            The open run, to `set` more on.

        Raises:
            BaseException: Whatever the block raised, after the run is
                closed with status `error`.
        """
        parent = self._runs[-1].started.run_id if self._runs else None
        started = RunStarted(
            run_id=self.run_id(key),
            parent_run_id=parent,
            run_type=run_type,
            name=name,
            start=self.clock.now(),
        )
        opened = _OpenRun(started=started, data=dict(data or {}))
        self._runs.append(opened)
        envelope = self._envelope(started)
        self._send(envelope, lambda output: output.write(envelope))
        self._send(envelope, lambda o: o.run_opened(envelope, data))
        status = OK_STATUS
        try:
            yield opened
        except BaseException:
            status = ERROR_STATUS
            raise
        finally:
            self._runs.pop()
            self._close(opened, status)

    def _close(self, opened: _OpenRun, status: str) -> None:
        started = opened.started
        url = (
            None
            if self.langsmith_prefix is None
            else self.langsmith_prefix + started.run_id
        )
        closed = Run(
            **started.model_dump(),
            end=self.clock.now(),
            status=OK_STATUS if status == OK_STATUS else ERROR_STATUS,
            langsmith_url=url,
            data=opened.data,
        )
        envelope = self._envelope(closed)
        self._send(envelope, lambda output: output.write(envelope))
        self._send(envelope, lambda o: o.run_closed(envelope, opened.io))

    def _envelope(self, frame: Frame) -> Envelope:
        self._seq += 1
        return Envelope.of(frame, self._seq, self._message)

    def _send(
        self, envelope: Envelope, deliver: Callable[[Output], None]
    ) -> None:
        """Delivers to each output; switches off one that raises."""
        failed: list[Output] = []
        for output in self.outputs:
            try:
                deliver(output)
            except Exception:
                # Design: telemetry never breaks play; the failure is
                # logged and reported once, then the output is off.
                _LOG.exception("observer output %s failed", output.name)
                failed.append(output)
        for output in failed:
            self.outputs.remove(output)
            self.emit(
                Error(
                    code="output_failed",
                    text=f"output {output.name} failed on frame "
                    f"{envelope.seq} ({envelope.type}) and is switched off",
                )
            )
