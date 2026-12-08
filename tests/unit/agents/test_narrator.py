"""The narrator, its styles and asides (M3 plan, T16)."""

from tabletop_gm.agents.narrator import narration_problem
from tabletop_gm.agents.styles import load_styles
from tabletop_gm.observe.protocol import Error, GmAside, Narration
from tabletop_gm.pipeline.briefs import sources_for
from tabletop_gm.pipeline.message import handle_message
from tabletop_gm.pipeline.transcript import Line
from tests.agent_helpers import Watched, form, scripted, thornfield

WALKED = form(text="You cross the muddy square to the trader's stall.")
NUMBERED = form(text="You take 12 quick steps to the trader's stall.")


def with_roles(tmp_path, *replies, observer=None):
    session = thornfield(tmp_path, observer)
    caller, model = scripted(*replies, session=session)
    session.caller = caller
    return session, model


def narrator_calls(session):
    return [c for c in session.call_log.lines if c.role == "narrator"]


def test_a_narration_is_sent_in_the_sessions_style(tmp_path):
    observer = Watched()
    session, model = with_roles(tmp_path, WALKED, observer=observer)

    result = handle_message(session, "walk to the trader")

    assert (
        result.narration == "You cross the muddy square to the trader's stall."
    )
    [told] = observer.of(Narration)
    assert told.text == result.narration
    assert told.style == "simple"
    system = model.sent[0][1][0].content
    assert "# Style: simple" in system
    assert "Write about 60 words." in model.sent[0][1][-1].content


def test_meta_switches_the_style_the_narrator_gets(tmp_path):
    meta = form(route="meta", setting="style", value="immersive")
    session, model = with_roles(tmp_path, meta, WALKED)
    handle_message(session, "use the immersive style")

    handle_message(session, "walk to the trader")

    system = model.sent[-1][1][0].content
    assert "# Style: immersive" in system


def test_a_mechanics_number_is_retried(tmp_path):
    session, model = with_roles(tmp_path, NUMBERED, WALKED)

    result = handle_message(session, "walk to the trader")

    assert result.narration is not None and "12" not in result.narration
    [call] = narrator_calls(session)
    assert call.attempts == 2 and call.valid
    assert "no numbers from the game's rules" in model.sent[-1][1][-1].content


def test_a_second_failure_uses_the_fallback_and_keeps_the_steps(tmp_path):
    observer = Watched()
    session, _ = with_roles(tmp_path, NUMBERED, NUMBERED, observer=observer)

    result = handle_message(session, "walk to the trader")

    fallback = load_styles().fallback
    assert result.narration == fallback
    [failed] = [e for e in observer.of(Error) if e.code == "agent_failed"]
    assert "narrator" in failed.text
    assert [n.text for n in observer.of(Narration)] == [fallback]
    [step] = result.steps
    assert step.command == "walk"
    assert session.transcript.entries[-1].narration == fallback


def test_a_question_to_the_gm_is_an_aside_not_an_npc_line(tmp_path):
    asked = form(route="question", question="Anyone selling weapons here?")
    answer = form(text="Your character has seen a trader in the square.")
    observer = Watched()
    session, model = with_roles(tmp_path, asked, answer, observer=observer)

    result = handle_message(session, "Anyone selling weapons around here?")

    [aside] = observer.of(GmAside)
    assert aside.reason == "question"
    assert aside.text == "Your character has seen a trader in the square."
    assert result.lines == [] and result.narration is None
    assert observer.of(Narration) == []
    assert "# Role: game master, answering out of character" in (
        model.sent[-1][1][0].content
    )
    assert "Anyone selling weapons here?" in model.sent[-1][1][-1].content


def test_steps_not_run_reach_the_narrator(tmp_path):
    juggle = form(
        route="action",
        steps=[
            {"unmatched": "juggle torches"},
            {"command": "walk", "args": {"toward": "trader"}},
        ],
    )
    back = form(text="The torches stay in their bracket. What do you do?")
    session, model = with_roles(tmp_path, juggle, back)

    handle_message(session, "I juggle torches, then walk over")

    briefing = model.sent[-1][1][-1].content
    assert "not done: juggle torches" in briefing
    assert "not done: walk trader" in briefing


def test_every_line_must_be_quoted_verbatim(tmp_path):
    session = thornfield(tmp_path)
    line = Line(speaker="npc.odo", words="Ten coins, friend.")
    sources = sources_for(session, session.player, lines=[line])

    problem = narration_problem("The trader names his price.", sources)

    assert problem is not None and "Ten coins, friend." in problem
    assert narration_problem('He says, "Ten coins, friend."', sources) is None


def test_names_and_handles_the_player_does_not_know_are_refused(tmp_path):
    session = thornfield(tmp_path)
    sources = sources_for(session, session.player)

    assert "Odo" in (narration_problem("Odo waves.", sources) or "")
    assert "npc.odo" in (narration_problem("npc.odo waves.", sources) or "")
    assert "goblin_2" in (
        narration_problem("You see goblin_2 nearby.", sources) or ""
    )
    assert narration_problem("The trader waves.", sources) is None


def test_a_told_price_may_be_said(tmp_path):
    session = thornfield(tmp_path)
    handle_message(session, "walk to the trader")
    handle_message(session, "buy the sword")
    before = sources_for(session, session.player)
    handle_message(session, "talk to the trader")  # the stand-in tells it
    after = sources_for(session, session.player)

    text = "The sword costs 10 coins."

    assert narration_problem(text, before) is not None
    assert narration_problem(text, after) is None
