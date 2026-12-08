"""LangSmith runs and recorded replay (ADR 0036, ADR 0039, ADR 0040).

A small scripted pipeline stands in for `handle_message` (M3 T14): an
interpreter call picks a command, the turn loop runs it, a narrator call
tells it; each message is one `chain` run around the rest.
"""

import json

from pydantic import BaseModel, ConfigDict

from tabletop_gm.agents.call import CALL_LOG, Caller, CallLog, call_role
from tabletop_gm.agents.model import FakeModel, Message
from tabletop_gm.agents.recorded import RecordedModel
from tabletop_gm.agents.roles import load_roles
from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.observe.clock import FixedClock
from tabletop_gm.observe.langsmith import LangSmith, langsmith_from_env
from tabletop_gm.observe.observer import Fanout
from tabletop_gm.observe.protocol import (
    MessageDone,
    MessageInput,
    MessageStarted,
    Narration,
)
from tabletop_gm.observe.trace_file import TRACE_FILE, TraceFile
from tabletop_gm.pipeline.loop import run
from tabletop_gm.pipeline.session import Session, start_session
from tabletop_gm.pipeline.transcript import Entry
from tests.conftest import ROOT
from tests.console_rules import order_problems, read_trace
from tests.observe_helpers import Says
from tests.stub_agent import gm_controllers

THORNFIELD = ROOT / "content/worlds/thornfield"
CLOCK = FixedClock(
    time="2026-12-08T09:00:00.000Z",
    session="00000000-0000-4000-8000-000000000004",
)
PREFIX = "https://smith.example/o/1/projects/p/2/r/"


class Pick(BaseModel):
    """The command the player means."""

    model_config = ConfigDict(extra="forbid")

    command: str
    args: dict[str, str]


class Told(BaseModel):
    """What happened, in the fiction."""

    model_config = ConfigDict(extra="forbid")

    text: str


class FakeSmith:
    """Keeps what would have gone to LangSmith."""

    def __init__(self) -> None:
        self.created: list[dict] = []
        self.updated: list[tuple[str, dict]] = []

    def create_run(self, **run) -> None:
        self.created.append(run)

    def update_run(self, run_id, **run) -> None:
        self.updated.append((run_id, run))


def message(session: Session, caller: Caller, text: str) -> None:
    m = session.next_message_id()
    obs = session.observer
    obs.emit(
        MessageStarted(
            input=MessageInput(kind="message", text=text), message_id=m
        )
    )
    with obs.run("chain", "message", m, {"input": text}):
        where = session.state.location_of(session.player)
        briefing = [
            Message(role="system", content="Read the player."),
            Message(role="user", content=f"At {where}. Player: {text}"),
        ]
        pick = call_role(caller, "interpreter", Pick, briefing, m)
        ran = run(
            session.engine,
            session.state,
            {
                **gm_controllers(session.state, session.engine.ruleset),
                session.player: Says(
                    CommandChoice(command=pick.command, args=pick.args)
                ),
            },
            session.dice,
            message=m,
            observer=obs,
            grids=session.grids,
        )
        session.record(ran.results)
        told = call_role(
            caller,
            "narrator",
            Told,
            [
                Message(role="system", content="Tell it."),
                Message(role="user", content=f"{len(ran.results)} results"),
            ],
            m,
        )
        obs.emit(Narration(text=told.text, style="simple"))
        session.transcript.add(
            Entry(
                message_id=m,
                player=session.player,
                text=text,
                narration=told.text,
            )
        )
    obs.emit(MessageDone(turn=None, player_turn=ran.player_turn))


SCRIPT = [
    '{"command": "walk", "args": {"toward": "npc.odo"}}',
    '{"text": "You cross the square to Odo\'s stall."}',
    '{"command": "buy"}',  # malformed: retried
    '{"command": "buy", "args": {"item": "item.sword"}}',
    '{"text": "Odo shakes his head: you have not asked the price."}',
]
TEXTS = ["I walk to Odo.", "I buy the sword."]


def play(folder, client, outputs=()):
    fanout = Fanout(
        [TraceFile(folder), *outputs], CLOCK, langsmith_prefix=PREFIX
    )
    session = start_session(
        THORNFIELD, "simple", fanout, sessions=folder, clock=CLOCK, seed=1
    )
    roles = load_roles(ROOT / "content/agents/roles.yaml")
    caller = Caller(
        roles=roles,
        clients={"zhipu": client},
        log=session.call_log,
        observer=fanout,
        clock=CLOCK,
    )
    for text in TEXTS:
        message(session, caller, text)
    return session


def test_a_message_is_one_langsmith_trace_whose_ids_match_the_frames(tmp_path):
    smith = FakeSmith()

    session = play(tmp_path, FakeModel(list(SCRIPT)), [LangSmith(smith, "gm")])

    frames = read_trace(session.folder / TRACE_FILE)
    assert order_problems(frames) == []
    runs = {
        f["payload"]["run_id"]: f["payload"]
        for f in frames
        if f["type"] == "run"
    }
    assert [r["id"] for r in smith.created] == [
        f["payload"]["run_id"] for f in frames if f["type"] == "run_started"
    ]
    roots = [r for r in smith.created if r["parent_run_id"] is None]
    assert [r["name"] for r in roots] == ["message", "message"]
    for created in smith.created:
        frame = runs[created["id"]]
        assert created["parent_run_id"] == frame["parent_run_id"]
        assert created["dotted_order"].endswith(created["id"])
        assert frame["langsmith_url"] == PREFIX + created["id"]
    first = roots[0]["id"]
    in_first = [r for r in smith.created if r["trace_id"] == first]
    assert {r["run_type"] for r in in_first} == {"chain", "llm", "tool"}
    llm = [r for r in in_first if r["run_type"] == "llm"]
    outputs = {run_id: u["outputs"] for run_id, u in smith.updated}
    assert outputs[llm[0]["id"]] == {
        "command": "walk",
        "args": {"toward": "npc.odo"},
    }


def test_tracing_is_off_unless_asked_for():
    assert langsmith_from_env({}) is None
    assert langsmith_from_env({"LANGSMITH_TRACING": "false"}) is None


def test_a_recorded_session_replays_with_identical_events_and_narrations(
    tmp_path,
):
    recorded = play(tmp_path / "live", FakeModel(list(SCRIPT)))
    lines = CallLog.read(recorded.folder / CALL_LOG)
    replayer = RecordedModel(lines)

    replayed = play(tmp_path / "replay", replayer)

    assert replayer.warnings == []
    assert replayed.event_log.read_bytes() == recorded.event_log.read_bytes()
    assert [e.narration for e in replayed.transcript.entries] == [
        e.narration for e in recorded.transcript.entries
    ]
    assert [line.attempts for line in lines] == [1, 1, 2, 1]


def test_a_changed_briefing_is_reported_as_a_warning(tmp_path):
    recorded = play(tmp_path / "live", FakeModel(list(SCRIPT)))
    lines = CallLog.read(recorded.folder / CALL_LOG)
    changed = [
        lines[0].model_copy(update={"briefing_hash": "0" * 64}),
        *lines[1:],
    ]
    replayer = RecordedModel(changed)

    play(tmp_path / "replay", replayer)

    assert replayer.warnings == [
        "call m1/agent1 (interpreter): briefing changed"
    ]


def test_the_call_log_joins_the_events_by_message(tmp_path):
    session = play(tmp_path, FakeModel(list(SCRIPT)))

    calls = {
        line.message_id for line in CallLog.read(session.folder / CALL_LOG)
    }
    events = {
        json.loads(e)["message"]
        for e in session.event_log.read_text().splitlines()
    }

    assert calls == {"m1", "m2"} and calls <= events
