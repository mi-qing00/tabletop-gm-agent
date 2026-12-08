"""The transcript and what each actor witnessed (ADR 0034, ADR 0035)."""

from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.observe.clock import FixedClock
from tabletop_gm.pipeline.session import start_session
from tabletop_gm.pipeline.transcript import (
    TRANSCRIPT_FILE,
    Entry,
    Line,
    Transcript,
)
from tests.conftest import ROOT
from tests.observe_helpers import play_message
from tests.scenarios.runner import load_scenario

THORNFIELD = ROOT / "content/worlds/thornfield"
V5 = ROOT / "tests/scenarios/v5_adventure.yaml"
CLOCK = FixedClock(
    time="2026-12-08T09:00:00.000Z",
    session="00000000-0000-4000-8000-000000000003",
)


def v5_by_message(folder):
    """Plays the v5 steps, one message each."""
    session = start_session(
        THORNFIELD, sessions=folder, clock=CLOCK, seed=load_scenario(V5).seed
    )
    for step in load_scenario(V5).steps:
        choice = CommandChoice(command=step.command, args=step.args)
        play_message(session, f"{step.command} {step.args}", choice)
    return session


def test_after_v5_the_transcript_has_one_entry_per_message_in_order(
    tmp_path,
):
    session = v5_by_message(tmp_path)
    steps = load_scenario(V5).steps

    entries = session.transcript.entries

    assert [e.message_id for e in entries] == [
        f"m{n}" for n in range(1, len(steps) + 1)
    ]
    assert [e.steps[0].command for e in entries] == [s.command for s in steps]
    saved = Transcript.load(session.folder / TRANSCRIPT_FILE)
    assert saved.entries == entries


def test_the_goblins_view_holds_nothing_said_in_the_square(tmp_path):
    session = v5_by_message(tmp_path)
    square = session.transcript.entries[0].location

    goblin = session.transcript.view("npc.goblin").entries
    odo = session.transcript.view("npc.odo").entries

    assert all(e.location != square for e in goblin)
    assert goblin, "the goblin saw the cave"
    assert any(e.location == square for e in odo)


def test_words_addressed_to_an_actor_are_witnessed_from_elsewhere():
    entry = Entry(
        message_id="m1",
        player="pc.hero",
        location="loc.square",
        present=["pc.hero"],
        lines=[Line(speaker="npc.crier", words="Hear ye!", to="npc.far")],
    )

    assert entry.witnessed_by("npc.far")
    assert not entry.witnessed_by("npc.elsewhere")


def test_a_view_gives_the_last_entries_oldest_first(tmp_path):
    transcript = Transcript(tmp_path / TRANSCRIPT_FILE)
    for n in range(1, 5):
        transcript.add(
            Entry(message_id=f"m{n}", player="pc.hero", present=["pc.hero"])
        )

    last = transcript.view("pc.hero").last(2)

    assert [e.message_id for e in last] == ["m3", "m4"]
    assert transcript.view("pc.hero").last(0) == []
