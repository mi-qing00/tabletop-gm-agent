"""The LangSmith output: our runs as a LangSmith trace (ADR 0039, 0040).

Design: we choose the run ids (`uuid5(session id, run key)`), so every
run's URL is known without asking LangSmith, and the console links to it
from the frames. The output creates a run when it opens and closes it
with its outputs; every other frame is ignored. It is on only when
`LANGSMITH_TRACING=true`; the SDK reads its key from the environment, and
the key never passes through this code.
"""

import importlib
import os
from collections.abc import Mapping
from typing import Any, Protocol

from tabletop_gm.observe.observer import RunIO
from tabletop_gm.observe.protocol import Envelope

TRACING_ENV = "LANGSMITH_TRACING"
"""Tracing is on only when this is `true`."""
PROJECT_ENV = "LANGSMITH_PROJECT"
"""The project runs go to."""
DEFAULT_PROJECT = "tabletop-gm"
"""The project when `LANGSMITH_PROJECT` is not set."""
_ON = "true"
_MICROSECOND_PAD = "000"
"""Our times have milliseconds; a dotted order wants microseconds."""


class LangSmithClient(Protocol):
    """The part of the LangSmith SDK's `Client` this output uses."""

    def create_run(self, **run: Any) -> None:
        """Creates a run.

        Args:
            **run: The run's fields: id, name, run_type, inputs,
                start_time, parent_run_id, trace_id, dotted_order,
                project_name.
        """
        ...

    def update_run(self, run_id: str, **run: Any) -> None:
        """Closes or updates a run.

        Args:
            run_id: The run.
            **run: end_time, inputs, outputs, error, extra.
        """
        ...


def _order_stamp(time: str, run_id: str) -> str:
    """One segment of a dotted order: `<start>Z<run id>`.

    Args:
        time: ISO 8601 with milliseconds and `Z`.
        run_id: The run.

    Returns:
        For example `20261208T090000120000Z<run id>`.
    """
    digits = "".join(c for c in time.removesuffix("Z") if c.isalnum())
    return f"{digits}{_MICROSECOND_PAD}Z{run_id}"


class LangSmith:
    """Sends runs to LangSmith; one trace per message (ADR 0039).

    Attributes:
        name: Names the output in an `output_failed` error.
        client: The LangSmith client.
        project: The project runs go to.
    """

    name = "langsmith"

    def __init__(self, client: LangSmithClient, project: str) -> None:
        """Creates the output.

        Args:
            client: The LangSmith client, or a fake in tests.
            project: The project runs go to.
        """
        self.client = client
        self.project = project
        self._orders: dict[str, str] = {}
        self._traces: dict[str, str] = {}

    def write(self, envelope: Envelope) -> None:
        """Ignored: LangSmith gets runs only.

        Args:
            envelope: Ignored.
        """
        del envelope

    def run_opened(self, envelope: Envelope, inputs: Any) -> None:
        """Creates the run, nested under its parent.

        Args:
            envelope: The `run_started` envelope.
            inputs: The data the run opened with.
        """
        p = envelope.payload
        run_id, parent = str(p["run_id"]), p["parent_run_id"]
        stamp = _order_stamp(str(p["start"]), run_id)
        if parent is None:
            self._orders[run_id], self._traces[run_id] = stamp, run_id
        else:
            self._orders[run_id] = f"{self._orders[parent]}.{stamp}"
            self._traces[run_id] = self._traces[parent]
        self.client.create_run(
            id=run_id,
            name=p["name"],
            run_type=p["run_type"],
            inputs=_as_mapping(inputs, {}),
            start_time=p["start"],
            parent_run_id=parent,
            trace_id=self._traces[run_id],
            dotted_order=self._orders[run_id],
            project_name=self.project,
        )

    def run_closed(self, envelope: Envelope, io: RunIO) -> None:
        """Closes the run with its outputs.

        Args:
            envelope: The `run` envelope.
            io: Inputs and outputs set while it was open: an agent call's
                messages and parsed form.
        """
        p = envelope.payload
        run_id = str(p["run_id"])
        update: dict[str, Any] = {
            "end_time": p["end"],
            "outputs": _as_mapping(io.outputs, p["data"]),
            "extra": {"metadata": p["data"]},
        }
        if io.inputs is not None:
            update["inputs"] = _as_mapping(io.inputs, {})
        if p["status"] == "error":
            update["error"] = "the run ended with an exception"
        self.client.update_run(run_id, **update)
        self._orders.pop(run_id, None)
        self._traces.pop(run_id, None)


def _as_mapping(value: Any, default: Mapping[str, Any]) -> dict[str, Any]:
    if value is None:
        return dict(default)
    if isinstance(value, Mapping):
        return dict(value)  # pyright: ignore[reportUnknownArgumentType]
    return {"value": value}


def tracing_on(environ: Mapping[str, str] | None = None) -> bool:
    """Whether LangSmith tracing is on.

    Args:
        environ: The environment; `os.environ` if None.

    Returns:
        True only when `LANGSMITH_TRACING` is `true`.
    """
    env = os.environ if environ is None else environ
    return env.get(TRACING_ENV, "").lower() == _ON


def langsmith_from_env(
    environ: Mapping[str, str] | None = None,
) -> tuple[LangSmith, str] | None:
    """Makes the LangSmith output if tracing is on.

    Uses the `langsmith` SDK, which reads `LANGSMITH_API_KEY` itself.

    Args:
        environ: The environment; `os.environ` if None.

    Returns:
        The output and the project's run URL prefix for `Fanout`, or None
        when tracing is off.

    Raises:
        ImportError: If tracing is on and the SDK is not installed.
    """
    if not tracing_on(environ):
        return None
    env = os.environ if environ is None else environ
    # Any: the SDK is optional and imported only when tracing is on.
    sdk: Any = importlib.import_module("langsmith")
    project = env.get(PROJECT_ENV, DEFAULT_PROJECT)
    client: LangSmithClient = sdk.Client()
    # Design: asked once per session, so every run's URL is known when it
    # opens (ADR 0040).
    found: Any = sdk.Client.read_project(client, project_name=project)
    prefix = f"{found.url}/r/"
    return LangSmith(client, project), prefix
