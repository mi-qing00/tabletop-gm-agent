"""A scripted session through Fanout and the trace file (ADR 0040)."""

from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.observe.clock import FixedClock
from tabletop_gm.observe.observer import Fanout
from tabletop_gm.observe.schemas import (
    CONSOLE_SCHEMA_DIR,
    stale_protocol_schemas,
)
from tabletop_gm.observe.trace_file import TRACE_FILE, TraceFile
from tabletop_gm.pipeline.session import start_session
from tests.conftest import ROOT
from tests.console_rules import order_problems, read_trace
from tests.observe_helpers import play_message
from tests.secrets_check import files_with_keys, plant_keys

THORNFIELD = ROOT / "content/worlds/thornfield"
CLOCK = FixedClock(
    time="2026-12-08T09:00:00.000Z",
    session="00000000-0000-4000-8000-000000000002",
)


def walk(toward: str) -> CommandChoice:
    return CommandChoice(command="walk", args={"toward": toward})


def go(direction: str) -> CommandChoice:
    return CommandChoice(command="go", args={"direction": direction})


BUY = CommandChoice(command="buy", args={"item": "item.sword"})
TALK = CommandChoice(command="talk", args={"target": "npc.odo"})


def played(folder):
    fanout = Fanout([TraceFile(folder)], CLOCK)
    session = start_session(
        THORNFIELD, "simple", fanout, sessions=folder, clock=CLOCK, seed=1
    )
    play_message(session, "I walk over to Odo.", walk("npc.odo"))
    play_message(session, "I buy the sword and chat.", BUY, TALK)
    play_message(session, "I buy the sword.", BUY)
    play_message(session, "I head east.", go("east"))
    return session, read_trace(session.folder / TRACE_FILE)


def test_a_scripted_session_passes_every_frame_order_rule(tmp_path):
    session, frames = played(tmp_path)

    assert order_problems(frames) == []
    assert frames[0]["payload"]["session"] == session.id
    assert [f["type"] for f in frames[:3]] == [
        "hello",
        "location",
        "command_result",
    ]
    done = [f for f in frames if f["type"] == "message_done"]
    assert [f["message_id"] for f in done] == ["m1", "m2", "m3", "m4"]


def test_each_engine_call_is_a_tool_run_naming_its_result(tmp_path):
    _, frames = played(tmp_path)
    by_seq = {f["seq"]: f for f in frames}

    tools = [
        f["payload"]
        for f in frames
        if f["type"] == "run" and f["payload"]["run_type"] == "tool"
    ]
    results = [by_seq[t["data"]["command_result_seq"]] for t in tools]

    assert [t["name"] for t in tools][:2] == ["walk", "end_turn"]
    assert all(r["type"] == "command_result" for r in results)
    refused = [t for t in tools if t["data"]["refusal_reason"]]
    assert refused and refused[0]["data"]["refusal_reason"] == "price_unknown"


def test_moving_somewhere_new_sends_its_location(tmp_path):
    session, frames = played(tmp_path)

    locations = [f for f in frames if f["type"] == "location"]

    assert [f["message_id"] for f in locations] == [None, "m4"]
    assert locations[-1]["payload"]["location"] == session.state.location_of(
        session.player
    )


def test_the_same_clock_and_seed_give_the_same_trace(tmp_path):
    first = played(tmp_path / "one")[1]
    second = played(tmp_path / "two")[1]

    assert first == second


def test_no_session_file_contains_a_key(tmp_path, monkeypatch):
    plant_keys(monkeypatch)

    session, _ = played(tmp_path)

    assert files_with_keys(session.folder) == []


def test_the_protocol_schemas_are_current():
    assert stale_protocol_schemas(ROOT / CONSOLE_SCHEMA_DIR) == []
