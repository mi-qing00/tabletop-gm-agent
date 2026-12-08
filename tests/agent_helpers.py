"""Sessions and scripted roles for agent and workflow tests.

Design: no test calls a real provider; every reply is scripted with
`FakeModel` (M3 plan, ground rules).
"""

import json
from contextlib import contextmanager
from pathlib import Path

from tabletop_gm.agents.call import Caller
from tabletop_gm.agents.model import FakeModel
from tabletop_gm.agents.roles import load_roles
from tabletop_gm.observe.clock import FixedClock
from tabletop_gm.observe.observer import NULL_SEQ, NullObserver
from tabletop_gm.observe.protocol import Frame
from tabletop_gm.pipeline.session import Session, start_session
from tests.conftest import ROOT

THORNFIELD = ROOT / "content/worlds/thornfield"
CLOCK = FixedClock(
    time="2026-12-08T09:00:00.000Z",
    session="00000000-0000-4000-8000-0000000000a1",
)
SEED = 1


class Watched(NullObserver):
    """Keeps every frame and every run opened, in order."""

    def __init__(self) -> None:
        self.frames: list[Frame] = []
        self.runs: list[tuple[str, str, str]] = []

    @contextmanager
    def run(self, run_type, name, key, data=None):
        self.runs.append((run_type, name, key))
        with super().run(run_type, name, key, data) as opened:
            yield opened

    def emit(self, frame: Frame) -> int:
        self.frames.append(frame)
        return NULL_SEQ

    def of(self, frame_type: type[Frame]) -> list[Frame]:
        return [f for f in self.frames if isinstance(f, frame_type)]


def thornfield(tmp_path: Path, observer=None) -> Session:
    """Starts a Thornfield session in a temporary folder."""
    return start_session(
        THORNFIELD,
        observer=observer,
        sessions=tmp_path / "sessions",
        clock=CLOCK,
        seed=SEED,
        git_commit="0" * 40,
    )


def form(**fields) -> str:
    """A scripted reply: a form's function-call arguments."""
    return json.dumps(fields)


def scripted(*replies: str, session: Session | None = None):
    """A caller whose every role answers from one script, in order.

    Returns:
        The caller and the fake model, to inspect what was sent.
    """
    model = FakeModel(list(replies))
    caller = Caller(
        roles=load_roles(ROOT / "content/agents/roles.yaml"),
        clients={"zhipu": model},
        clock=CLOCK,
        **(
            {"log": session.call_log, "observer": session.observer}
            if session
            else {}
        ),
    )
    return caller, model


class ByForm:
    """A form client that answers each form from its own script.

    Each form's replies are given in order; once its script runs out,
    the form's last reply repeats. Lets a long session be scripted per
    role, without counting every call.
    """

    def __init__(self, **scripts: list[str]) -> None:
        self.scripts = {
            name: list(replies) for name, replies in scripts.items()
        }
        self.sent: list[tuple[str, list]] = []

    def reply_form(self, messages, form, sampling):
        name = form.__name__
        script = self.scripts[name]
        raw = script.pop(0) if len(script) > 1 else script[0]
        self.sent.append((name, list(messages)))
        return FakeModel([raw]).reply_form(messages, form, sampling)
