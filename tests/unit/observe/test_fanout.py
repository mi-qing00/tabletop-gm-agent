"""Fanout: numbering, messages, runs and failing outputs (ADR 0040)."""

import uuid

import pytest

from tabletop_gm.observe.clock import FixedClock
from tabletop_gm.observe.observer import Fanout, NoSession, RunIO
from tabletop_gm.observe.protocol import (
    Envelope,
    Hello,
    MessageDone,
    MessageInput,
    MessageStarted,
    Narration,
)
from tests.console_rules import order_problems

SESSION = "00000000-0000-4000-8000-000000000001"
CLOCK = FixedClock(time="2026-12-08T09:00:00.000Z", session=SESSION)
HELLO = Hello(
    session=SESSION,
    versions={"ruleset": "1", "world": "1", "prompts": "none"},
    git_commit=None,
    player="pc.hero",
    style=None,
    started_at=CLOCK.time,
)


class Kept:
    """An output that keeps what it is given."""

    def __init__(self, name: str = "kept") -> None:
        self.name = name
        self.envelopes: list[Envelope] = []
        self.opened: list[tuple[str, object]] = []
        self.closed: list[tuple[str, RunIO]] = []

    def write(self, envelope: Envelope) -> None:
        self.envelopes.append(envelope)

    def run_opened(self, envelope: Envelope, inputs) -> None:
        self.opened.append((envelope.payload["name"], inputs))

    def run_closed(self, envelope: Envelope, io: RunIO) -> None:
        self.closed.append((envelope.payload["name"], io))

    def frames(self) -> list[dict]:
        return [e.model_dump(mode="json") for e in self.envelopes]


class Breaks(Kept):
    """An output that raises on its `after`-th frame."""

    def __init__(self, after: int) -> None:
        super().__init__("breaks")
        self.after = after

    def write(self, envelope: Envelope) -> None:
        if len(self.envelopes) + 1 >= self.after:
            raise OSError("disk full")
        super().write(envelope)


def started(message: str) -> MessageStarted:
    return MessageStarted(
        input=MessageInput(kind="message", text="hi"), message_id=message
    )


DONE = MessageDone(turn=None, player_turn="new")


def test_frames_are_numbered_and_carry_their_message():
    kept = Kept()
    fanout = Fanout([kept], CLOCK)

    fanout.emit(HELLO)
    fanout.emit(started("m1"))
    fanout.emit(Narration(text="Rain.", style="simple"))
    fanout.emit(DONE)

    assert [(e.seq, e.type, e.message_id) for e in kept.envelopes] == [
        (1, "hello", None),
        (2, "message_started", "m1"),
        (3, "narration", "m1"),
        (4, "message_done", "m1"),
    ]
    assert "message_id" not in kept.envelopes[1].payload
    assert order_problems(kept.frames()) == []


def test_runs_nest_and_take_ids_from_the_session_and_key():
    kept = Kept()
    fanout = Fanout([kept], CLOCK, langsmith_prefix="https://ls/r/")
    fanout.emit(HELLO)
    fanout.emit(started("m1"))

    with fanout.run("chain", "message", "m1", {"input": "hi"}) as outer:
        with fanout.run("llm", "narrator", "call-1") as inner:
            inner.set(data={"tokens_in": 3}, inputs=["msg"], outputs={"x": 1})
        outer.set(data={"more": True})
    fanout.emit(DONE)

    runs = [e.payload for e in kept.envelopes if e.type == "run"]
    inner_run, outer_run = runs
    assert outer_run["run_id"] == str(uuid.uuid5(uuid.UUID(SESSION), "m1"))
    assert inner_run["parent_run_id"] == outer_run["run_id"]
    assert outer_run["data"] == {"input": "hi", "more": True}
    assert inner_run["data"] == {"tokens_in": 3}
    assert inner_run["langsmith_url"] == "https://ls/r/" + inner_run["run_id"]
    assert (inner_run["start"], inner_run["end"]) == (CLOCK.time, CLOCK.time)
    assert kept.opened == [("message", {"input": "hi"}), ("narrator", None)]
    assert kept.closed[0] == ("narrator", RunIO(["msg"], {"x": 1}))
    assert "msg" not in str(kept.frames())
    assert order_problems(kept.frames()) == []


def test_a_run_closed_by_an_exception_has_status_error_and_reraises():
    kept = Kept()
    fanout = Fanout([kept], CLOCK)
    fanout.emit(HELLO)
    fanout.emit(started("m1"))

    with (
        pytest.raises(ZeroDivisionError),
        fanout.run("chain", "message", "m1"),
    ):
        _ = 1 / 0
    fanout.emit(DONE)

    [run] = [e.payload for e in kept.envelopes if e.type == "run"]
    assert run["status"] == "error"
    assert order_problems(kept.frames()) == []


def test_a_run_before_hello_has_no_session():
    fanout = Fanout([Kept()], CLOCK)

    with pytest.raises(NoSession), fanout.run("chain", "message", "m1"):
        pass


def test_a_failing_output_is_switched_off_with_one_error_frame():
    kept, breaks = Kept(), Breaks(after=3)
    fanout = Fanout([breaks, kept], CLOCK)

    fanout.emit(HELLO)
    fanout.emit(started("m1"))
    fanout.emit(Narration(text="Rain.", style="simple"))
    fanout.emit(Narration(text="More rain.", style="simple"))
    fanout.emit(DONE)

    assert fanout.outputs == [kept]
    types = [e.type for e in kept.envelopes]
    assert types == [
        "hello",
        "message_started",
        "narration",
        "error",
        "narration",
        "message_done",
    ]
    error = kept.envelopes[3]
    assert error.payload["code"] == "output_failed"
    assert "breaks" in error.payload["text"]
    assert error.message_id == "m1"
    assert [e.type for e in breaks.envelopes] == ["hello", "message_started"]


def test_a_failing_output_never_stops_a_run():
    kept, breaks = Kept(), Breaks(after=1)
    fanout = Fanout([breaks, kept], CLOCK)
    fanout.emit(HELLO)

    with fanout.run("chain", "message", "m1") as opened:
        opened.set(data={"ok": True})

    assert [e.type for e in kept.envelopes] == [
        "hello",
        "error",
        "run_started",
        "run",
    ]
