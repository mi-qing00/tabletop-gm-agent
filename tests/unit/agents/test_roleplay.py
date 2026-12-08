"""The roleplay agent plays Odo from his own perspective (M3 plan, T15)."""

from tabletop_gm.agents.call import INVALID_REPLY
from tabletop_gm.observe.protocol import Error
from tabletop_gm.pipeline.message import handle_message
from tests.agent_helpers import Watched, form, scripted, thornfield

TELL_PRICE = form(
    command="tell",
    args={"to": "traveler", "fact": "sword.price"},
    line="Ten coins, friend.",
)
NOTHING = form()
"""Odo does nothing, e.g. when the sale itself addresses him."""
OFF_MENU = form(command="attack", args={"target": "traveler"})
TOLD = form(text='The trader leans on his stall. "Ten coins, friend."')
"""The narrator, quoting Odo's line."""
QUIET = form(text="The trader watches you.")


def at_the_stall(tmp_path, *replies, observer=None):
    """A session at Odo's stall after a refused buy, roleplay scripted."""
    session = thornfield(tmp_path, observer)
    handle_message(session, "walk to the trader")
    handle_message(session, "buy the sword")  # refused: price unknown
    caller, model = scripted(*replies, session=session)
    session.caller = caller
    return session, model


def roleplay_calls(session):
    return [line for line in session.call_log.lines if line.role == "roleplay"]


def test_odo_tells_the_price_and_the_next_buy_succeeds(tmp_path):
    session, _ = at_the_stall(
        tmp_path, TELL_PRICE, TOLD, NOTHING, form(text="You buy the sword.")
    )

    talked = handle_message(session, "talk to the trader")
    bought = handle_message(session, "buy the sword")

    [line] = talked.lines
    assert line.speaker == "npc.odo"
    assert line.words == "Ten coins, friend."
    assert line.to == session.player
    [step] = bought.steps
    assert step.command == "buy" and step.refusal is None
    assert "item.sword" in session.state.get(session.player).inventory
    [entry] = [e for e in session.transcript.entries if e.lines]
    assert entry.lines == talked.lines


def test_a_command_off_odos_menu_is_retried(tmp_path):
    session, model = at_the_stall(tmp_path, OFF_MENU, TELL_PRICE, TOLD)

    handle_message(session, "talk to the trader")

    [call] = roleplay_calls(session)
    assert call.attempts == 2 and call.valid
    retry = model.sent[1][1][-1].content
    assert "'attack' is not in your catalogue" in retry


def test_odos_briefing_holds_only_what_odo_knows(tmp_path):
    session, model = at_the_stall(tmp_path, TELL_PRICE, TOLD)

    handle_message(session, "talk to the trader")

    [(_, messages), _] = model.sent
    briefing = "\n".join(m.content for m in messages)
    assert "A wiry trader" in briefing  # his own persona
    assert "asked to buy your sword" in briefing
    assert "bacon" not in briefing  # the goblin's facts and the cave's
    assert "small, quick and cornered" not in briefing
    assert "npc." not in briefing and "item." not in briefing


def test_words_spoken_to_odo_reach_his_briefing(tmp_path):
    talk = form(
        route="action",
        steps=[
            {
                "command": "talk",
                "args": {"target": "trader"},
                "words": "How much for the sword?",
            }
        ],
    )
    session, model = at_the_stall(tmp_path, talk, TELL_PRICE, TOLD)

    handle_message(session, "How much for the sword, friend?")

    _, messages = model.sent[1]
    assert 'They said: "How much for the sword?"' in messages[-1].content


def test_a_failed_roleplay_costs_odo_his_turn_only(tmp_path):
    observer = Watched()
    session, _ = at_the_stall(
        tmp_path, OFF_MENU, OFF_MENU, QUIET, observer=observer
    )

    result = handle_message(session, "talk to the trader")

    [error] = [e for e in observer.of(Error) if e.code == "agent_failed"]
    assert "npc.odo" in error.text and INVALID_REPLY in error.text
    assert result.lines == []
    assert result.player_turn == "new"
    [call] = roleplay_calls(session)
    assert call.failure == INVALID_REPLY
