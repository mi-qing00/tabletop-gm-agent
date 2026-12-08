"""Sessions: ids, files, message ids and hook 1 (ADR 0040)."""

import json

from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.observe.clock import FixedClock
from tabletop_gm.observe.observer import NULL_SEQ
from tabletop_gm.observe.protocol import (
    CommandResultFrame,
    Frame,
    Hello,
    Location,
)
from tabletop_gm.pipeline.loop import run
from tabletop_gm.pipeline.session import EVENT_LOG, Session, start_session
from tests.conftest import ROOT
from tests.stub_agent import gm_controllers

THORNFIELD = ROOT / "content/worlds/thornfield"
CLOCK = FixedClock(
    time="2026-12-08T09:00:00.000Z",
    session="00000000-0000-4000-8000-000000000001",
)
COMMIT = "0" * 40


class Frames:
    """An observer that keeps the frames it is sent."""

    def __init__(self) -> None:
        self.frames: list[Frame] = []

    def run(self, run_type, name, key, data=None):
        raise AssertionError("hook 1 opens no run")

    def emit(self, frame: Frame) -> int:
        self.frames.append(frame)
        return NULL_SEQ


class Says:
    """A player whose message is the given choices."""

    decided_by = None

    def __init__(self, *choices: CommandChoice) -> None:
        self.choices = list(choices)

    def choose(self, state, actor):
        return self.choices.pop(0) if self.choices else None


def send(session: Session, *choices: CommandChoice) -> str:
    message = session.next_message_id()
    controllers = {
        **gm_controllers(session.state, session.engine.ruleset),
        session.player: Says(*choices),
    }
    ran = run(
        session.engine,
        session.state,
        controllers,
        session.dice,
        message=message,
    )
    session.record(ran.results)
    return message


def fixed_session(folder, observer=None) -> Session:
    return start_session(
        THORNFIELD,
        "simple",
        observer,
        sessions=folder,
        clock=CLOCK,
        seed=1,
        git_commit=COMMIT,
    )


WALK = CommandChoice(command="walk", args={"toward": "npc.odo"})
BUY = CommandChoice(command="buy", args={"item": "item.sword"})


def test_two_sessions_get_different_ids(tmp_path):
    first = start_session(THORNFIELD, sessions=tmp_path)
    second = start_session(THORNFIELD, sessions=tmp_path)

    assert first.id != second.id
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        [first.id, second.id]
    )


def test_a_session_keeps_its_files_in_its_own_folder(tmp_path):
    session = fixed_session(tmp_path)

    assert session.folder == tmp_path / CLOCK.session
    assert session.event_log == session.folder / EVENT_LOG
    assert session.event_log.read_text().count("\n") > 0


def test_an_injected_clock_and_id_give_byte_identical_sessions(tmp_path):
    def played(folder) -> tuple[bytes, list[Frame]]:
        observer = Frames()
        session = fixed_session(folder, observer)
        send(session, WALK)
        send(session, BUY)
        return session.event_log.read_bytes(), observer.frames

    first = played(tmp_path / "one")
    second = played(tmp_path / "two")

    assert first == second


def test_messages_are_numbered_from_m1(tmp_path):
    session = fixed_session(tmp_path)

    assert [session.next_message_id() for _ in range(3)] == ["m1", "m2", "m3"]


def test_every_command_a_message_runs_records_its_id(tmp_path):
    session = fixed_session(tmp_path)
    begun = session.event_log.read_text().splitlines()

    walked = send(session, WALK)
    after_walk = session.event_log.read_text().splitlines()
    # The refused buy addresses Odo; the talk ends the turn and Odo's
    # reaction, chosen by his controller, plays in the same message.
    talked = send(
        session,
        BUY,
        CommandChoice(command="talk", args={"target": "npc.odo"}),
    )
    after_talk = session.event_log.read_text().splitlines()

    def messages(lines):
        return {json.loads(line)["message"] for line in lines}

    assert messages(begun) == {None}
    assert messages(after_walk[len(begun) :]) == {walked}
    told = after_talk[len(after_walk) :]
    assert messages(told) == {talked}
    assert any('"type":"knowledge.revealed"' in line for line in told)


def test_hook_1_sends_hello_location_and_the_begin_result(tmp_path):
    observer = Frames()

    session = fixed_session(tmp_path, observer)

    hello, location, begun = observer.frames
    assert isinstance(hello, Hello)
    assert (hello.session, hello.player, hello.style) == (
        CLOCK.session,
        "pc.traveler",
        "simple",
    )
    assert hello.started_at == CLOCK.time and hello.git_commit == COMMIT
    assert hello.versions == session.engine.versions.model_dump()
    assert isinstance(location, Location)
    assert location.location == session.state.location_of("pc.traveler")
    assert isinstance(begun, CommandResultFrame)
    assert begun.call == "begin" and begun.command_id is None
    assert begun.events and begun.state == session.state.model_dump(
        mode="json"
    )
