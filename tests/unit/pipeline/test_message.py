"""Handling messages: routes, steps and hooks 2, 3, 8, 9 (M3 plan, T14)."""

import pytest

from tabletop_gm.agents.interpreter import ACTION, Interpreted, ResolvedStep
from tabletop_gm.observe.observer import Fanout
from tabletop_gm.observe.protocol import Error, GmAside, MessageDone
from tabletop_gm.observe.trace_file import TRACE_FILE, TraceFile
from tabletop_gm.pipeline.message import NoAgents, handle_message
from tabletop_gm.pipeline.routes import ROUTES, MessageContext
from tabletop_gm.pipeline.session import start_session
from tests.agent_helpers import (
    CLOCK,
    SEED,
    THORNFIELD,
    Watched,
    form,
    scripted,
    thornfield,
)
from tests.console_rules import order_problems, read_trace

TO_THE_CAVE = [
    "walk to the trader",
    "buy the sword",  # refused: the price is unknown
    "talk to the trader",  # the turn ends; the trader tells the price
    "buy the sword",
    "wield the sword",
    "go east",
    "go east",  # refused: the gate is shut
    "open the gate",
    "go east",
]


def to_the_cave(session):
    for text in TO_THE_CAVE:
        handle_message(session, text)


def test_typed_text_reaches_the_cave_through_the_fast_path(tmp_path):
    session = thornfield(tmp_path)

    to_the_cave(session)

    state = session.state
    assert state.location_of(session.player) == "loc.cave"
    assert "item.sword" in state.get(session.player).inventory
    routes = [e.route for e in session.transcript.entries]
    assert routes == ["action"] * len(TO_THE_CAVE)


def test_a_refused_step_is_kept_with_its_reason(tmp_path):
    session = thornfield(tmp_path)
    handle_message(session, "walk to the trader")

    result = handle_message(session, "buy the sword")

    [step] = result.steps
    assert step.command == "buy" and step.refusal == "price_unknown"
    assert result.stopped is not None and result.stopped.reason == "refused"
    assert result.player_turn == "continues"


def test_a_move_that_stops_short_keeps_the_next_step(tmp_path):
    session = thornfield(tmp_path)
    to_the_cave(session)
    steps = (
        ResolvedStep(command="walk", args={"toward": "npc.goblin"}),
        ResolvedStep(command="attack", args={"target": "npc.goblin"}),
    )
    ctx = MessageContext(
        session, None, "m99", "rush the goblin", Interpreted(ACTION, steps)
    )

    result = ROUTES.get(ACTION)(ctx)

    [walked] = result.steps
    assert walked.command == "walk" and walked.refusal is None
    assert result.stopped is not None
    assert result.stopped.reason == "stopped_short"
    [left] = result.steps_left
    assert left.command == "attack"
    assert result.stopped.steps_left == [
        {"command": "attack", "args": {"target": "npc.goblin"}}
    ]


def test_an_unmatched_step_is_refused_and_stops_the_rest(tmp_path):
    juggle = form(
        route="action",
        steps=[
            {"unmatched": "juggle torches"},
            {"command": "walk", "args": {"toward": "trader"}},
        ],
    )
    observer = Watched()
    session = thornfield(tmp_path, observer)
    told = form(text="The torches stay where they are. What do you do?")
    caller, _ = scripted(juggle, told, session=session)
    session.caller = caller

    result = handle_message(session, "I juggle torches, then walk over")

    [step] = result.steps
    assert step.unmatched == "juggle torches"
    assert step.refusal == "not_supported_yet"
    assert result.stopped is not None and result.stopped.reason == "unmatched"
    assert [s.command for s in result.steps_left] == ["walk"]


def test_message_done_carries_the_turn_player_turn_and_stopped(tmp_path):
    observer = Watched()
    session = thornfield(tmp_path, observer)
    handle_message(session, "walk to the trader")

    handle_message(session, "buy the sword")

    done = observer.of(MessageDone)
    assert [d.player_turn for d in done] == ["new", "continues"]
    assert done[-1].turn is not None
    assert done[-1].turn["actor"] == session.player
    assert done[-1].stopped is not None
    assert done[-1].stopped.reason == "refused"


def test_hooks_2_and_3_open_a_message_and_a_workflow_run(tmp_path):
    observer = Watched()
    session = thornfield(tmp_path, observer)

    handle_message(session, "go east")

    assert observer.runs[0] == ("chain", "message", "m1")
    assert observer.runs[1] == ("chain", "workflow", "m1/workflow")
    assert observer.runs[2] == ("tool", "go", "m1/call1")


def test_a_clarify_reply_speaks_one_aside_and_runs_nothing(tmp_path):
    observer = Watched()
    session = thornfield(tmp_path, observer)
    caller, _ = scripted(
        form(route="clarify", question="Which one?"), session=session
    )
    session.caller = caller
    before = session.state

    result = handle_message(session, "attack him")

    assert session.state is before
    [aside] = observer.of(GmAside)
    assert aside.reason == "clarify"
    assert result.route == "clarify"
    assert session.transcript.entries[-1].asides[0].text == "Which one?"


def test_meta_switches_the_narration_style(tmp_path):
    observer = Watched()
    session = thornfield(tmp_path, observer)
    caller, _ = scripted(
        form(route="meta", setting="style", value="immersive"),
        session=session,
    )
    session.caller = caller

    handle_message(session, "(more detail please)")

    assert session.style == "immersive"
    [aside] = observer.of(GmAside)
    assert aside.reason == "meta" and "immersive" in aside.text


def test_no_roles_and_no_fast_path_reading_is_an_error(tmp_path):
    observer = Watched()
    session = thornfield(tmp_path, observer)

    with pytest.raises(NoAgents):
        handle_message(session, "I look around thoughtfully")

    [error] = observer.of(Error)
    assert error.code == "crash"
    assert isinstance(observer.frames[-1], MessageDone)


def test_an_agent_failure_is_reported_and_narrated_in_fiction(tmp_path):
    observer = Watched()
    session = thornfield(tmp_path, observer)
    bad = form(route="action", steps=[{"command": "fly", "args": {}}])
    caller, _ = scripted(bad, bad, session=session)
    session.caller = caller

    result = handle_message(session, "I fly away")

    [error] = observer.of(Error)
    assert error.code == "agent_failed" and "interpreter" in error.text
    assert result.narration is not None
    assert isinstance(observer.frames[-1], MessageDone)


def test_a_crash_closes_runs_as_errors_and_still_ends_the_message(
    tmp_path, monkeypatch
):
    session = start_session(
        THORNFIELD,
        observer=Fanout([TraceFile(tmp_path)], CLOCK),
        sessions=tmp_path,
        clock=CLOCK,
        seed=SEED,
        git_commit="0" * 40,
    )

    def broken(ctx):
        raise RuntimeError("the workflow broke")

    monkeypatch.setattr(ROUTES, "_items", {**ROUTES.snapshot(), ACTION: broken})

    with pytest.raises(RuntimeError, match="the workflow broke"):
        handle_message(session, "go east")

    frames = read_trace(session.folder / TRACE_FILE)
    assert order_problems(frames) == []
    kinds = [f["type"] for f in frames]
    assert kinds[-1] == "message_done"
    [error] = [f for f in frames if f["type"] == "error"]
    assert error["payload"]["code"] == "crash"
    closed = [f["payload"]["status"] for f in frames if f["type"] == "run"]
    assert closed == ["error", "error"]
