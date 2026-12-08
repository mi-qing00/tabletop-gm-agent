"""The trace-file output: a session's frames, one per line (ADR 0040).

`sessions/<session id>/trace.jsonl` is what the console opens as a
recording. Each frame is written and flushed when emitted, so a crashed
session still leaves a readable file up to the crash.
"""

from pathlib import Path
from typing import Any

from tabletop_gm.observe.observer import RunIO
from tabletop_gm.observe.protocol import Envelope, Hello

TRACE_FILE = "trace.jsonl"
"""The trace file's name in a session's folder."""


class NotHello(ValueError):
    """A trace file's first frame was not `hello`."""


class TraceFile:
    """Appends every envelope to a trace file; ignores inputs and outputs.

    The file is `<sessions>/<session id>/trace.jsonl`; the session id comes
    from the first frame, which is always `hello`.

    Attributes:
        name: Names the output in an `output_failed` error.
        sessions: The folder session folders are in.
        path: The file; None until the `hello` frame.
    """

    name = "trace_file"

    def __init__(self, sessions: Path) -> None:
        """Creates the output; the file is created on the first frame.

        Args:
            sessions: The folder session folders are in.
        """
        self.sessions = sessions
        self.path: Path | None = None

    def write(self, envelope: Envelope) -> None:
        """Appends one frame and flushes it.

        Args:
            envelope: The frame.

        Raises:
            NotHello: If the first frame is not `hello`.
        """
        if self.path is None:
            if envelope.type != Hello.TYPE:
                raise NotHello(f"first frame is {envelope.type}, not hello")
            folder = self.sessions / str(envelope.payload["session"])
            folder.mkdir(parents=True, exist_ok=True)
            self.path = folder / TRACE_FILE
        with self.path.open("a", encoding="utf-8") as trace:
            trace.write(envelope.model_dump_json() + "\n")

    def run_opened(self, envelope: Envelope, inputs: Any) -> None:
        """Ignored: the `run_started` frame was written by `write`.

        Args:
            envelope: Ignored.
            inputs: Ignored; never written.
        """
        del envelope, inputs

    def run_closed(self, envelope: Envelope, io: RunIO) -> None:
        """Ignored: the `run` frame was written by `write`.

        Args:
            envelope: Ignored.
            io: Ignored; never written.
        """
        del envelope, io
