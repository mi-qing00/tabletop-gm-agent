"""The interpreter and routes, with scripted replies (M3 plan, T12)."""

import pytest

from tabletop_gm.agents.call import INVALID_REPLY, AgentFailed
from tabletop_gm.agents.interpreter import (
    ACTION,
    CLARIFY,
    Interpreted,
    ResolvedStep,
    interpret,
)
from tabletop_gm.observe.protocol import GmAside
from tabletop_gm.pipeline.briefs import sources_for
from tabletop_gm.pipeline.routes import (
    NOT_SUPPORTED_YET,
    ROUTES,
    MessageContext,
    unmatched_refusal,
)
from tests.agent_helpers import Watched, form, scripted, thornfield

WALK = {"command": "walk", "args": {"toward": "trader"}}
WALK_TO_TRADER = form(route="action", steps=[WALK])
WALK_TO_DRAGON = form(
    route="action", steps=[{"command": "walk", "args": {"toward": "dragon"}}]
)


@pytest.fixture
def session(tmp_path):
    return thornfield(tmp_path)


def _sources(session, words="I walk over to the trader."):
    return sources_for(session, session.player, player_words=words)


def test_a_step_names_things_by_handle_and_runs_with_ids(session):
    caller, _ = scripted(WALK_TO_TRADER)

    got = interpret(caller, _sources(session), "m1")

    assert got.route == ACTION
    [step] = got.steps
    assert step.command == "walk"
    assert step.args == {"toward": "npc.odo"}
    assert step.handles == {"toward": "trader"}


def test_the_prompt_has_instructions_and_no_author_id(session):
    caller, model = scripted(WALK_TO_TRADER)

    interpret(caller, _sources(session), "m1")

    [(_, messages)] = model.sent
    system, user = messages
    assert "Role: interpreter" in system.content
    assert "npc.odo" not in user.content and "pc.traveler" not in user.content


def test_an_unknown_handle_gets_one_retry_with_the_error(session):
    caller, model = scripted(WALK_TO_DRAGON, WALK_TO_TRADER)

    got = interpret(caller, _sources(session), "m1")

    assert got.steps[0].args == {"toward": "npc.odo"}
    retry = model.sent[1][1]
    assert "dragon" in retry[-1].content


def test_a_second_unknown_handle_is_an_agent_failure(session):
    caller, _ = scripted(WALK_TO_DRAGON, WALK_TO_DRAGON)

    with pytest.raises(AgentFailed) as failed:
        interpret(caller, _sources(session), "m1")

    assert failed.value.reason == INVALID_REPLY


@pytest.mark.parametrize(
    "bad",
    [
        # Not in the traveler's freeform catalogue: GM only, combat only.
        {"command": "refuse", "args": {"target": "trader"}},
        {"command": "dash", "args": {}},
        # Wrong parameters, a non-character as a character.
        {"command": "walk", "args": {"to": "trader"}},
        {"command": "talk", "args": {"target": "sword"}},
        # Neither a command nor words.
        {},
        # A label set not offered, and a label not in its set.
        {**WALK, "labels": {"attitude": "friendly"}},
        {**WALK, "labels": {"circumstance": "lucky"}},
    ],
)
def test_a_step_off_the_briefing_is_retried(session, bad):
    caller, model = scripted(form(route="action", steps=[bad]), WALK_TO_TRADER)

    interpret(caller, _sources(session), "m1")

    assert len(model.sent) == 2


def test_a_label_from_an_offered_set_is_kept(session):
    step = {
        "command": "walk",
        "args": {"toward": "trader"},
        "labels": {"circumstance": "favourable"},
    }
    caller, _ = scripted(form(route="action", steps=[step]))

    got = interpret(caller, _sources(session), "m1")

    assert got.steps[0].labels == {"circumstance": "favourable"}


def test_a_fact_the_player_does_not_know_is_retried(session):
    tell = {"command": "tell", "args": {"to": "trader", "fact": "sword.price"}}
    known = {"command": "tell", "args": {"to": "trader", "fact": "square.look"}}
    caller, _ = scripted(
        form(route="action", steps=[tell]), form(route="action", steps=[known])
    )

    got = interpret(caller, _sources(session), "m1")

    assert got.steps[0].args["fact"] == "loc.square.look"


def test_a_clarify_reply_needs_its_question(session):
    caller, model = scripted(
        form(route="clarify"), form(route="clarify", question="Which one?")
    )

    got = interpret(caller, _sources(session), "m1")

    assert got.route == CLARIFY and got.question == "Which one?"
    assert len(model.sent) == 2


def test_a_clarify_runs_nothing_and_asks_one_aside(tmp_path):
    observer = Watched()
    session = thornfield(tmp_path, observer)
    before = session.state
    caller, _ = scripted(session=session)
    asked = Interpreted(route=CLARIFY, question="Odo or the guard?")

    result = ROUTES.get(CLARIFY)(
        MessageContext(session, caller, "m1", "talk to him", asked)
    )

    assert session.state is before
    [aside] = observer.of(GmAside)
    assert aside.text == "Odo or the guard?" and aside.reason == "clarify"
    assert result.asides[0].text == "Odo or the guard?"
    assert result.steps == [] and result.narration is None


def test_an_unmatched_step_is_refused_as_not_supported_yet(session):
    juggle = {"unmatched": "juggle three torches"}
    caller, _ = scripted(form(route="action", steps=[juggle]))

    got = interpret(caller, _sources(session), "m1")

    [step] = got.steps
    assert step == ResolvedStep(command=None, unmatched="juggle three torches")
    assert unmatched_refusal(step).reason == NOT_SUPPORTED_YET


@pytest.mark.parametrize("route", ["question", "meta"])
def test_questions_and_meta_carry_no_steps(session, route):
    caller, model = scripted(
        form(route=route, steps=[{"unmatched": "x"}]), form(route=route)
    )

    got = interpret(caller, _sources(session), "m1")

    assert got.route == route and got.steps == ()
    assert len(model.sent) == 2
