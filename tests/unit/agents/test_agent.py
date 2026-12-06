import pytest

from tabletop_gm.agents.base import AgentFailed
from tabletop_gm.agents.model import FakeModel
from tests.unit.agents.conftest import Choice, Chooser

GOOD = '{"command": "talk", "target": "npc.odo"}'


def test_a_valid_reply_returns_the_parsed_output(config, view, blocks):
    model = FakeModel(script=[GOOD])

    run = Chooser(model, config, blocks).run(view)

    assert run.output == Choice(command="talk", target="npc.odo")
    assert run.record.attempts == 1
    assert run.record.role == "chooser"
    assert run.record.blocks_on == ("scene", "precedents")


def test_an_invalid_reply_is_retried_with_the_error(config, view, blocks):
    model = FakeModel(script=["no idea", GOOD])

    run = Chooser(model, config, blocks).run(view)

    assert run.output.target == "npc.odo"
    assert run.record.attempts == 2
    [_, (_, retry)] = model.sent
    assert retry[-2].content == "no idea"
    assert "no JSON object" in retry[-1].content


def test_the_validate_hook_triggers_a_retry(config, view, blocks):
    wrong = '{"command": "attack", "target": "npc.goblin"}'
    model = FakeModel(script=[wrong, GOOD])

    run = Chooser(model, config, blocks).run(view)

    assert run.record.attempts == 2
    assert "npc.goblin is not here" in model.sent[1][1][-1].content


def test_two_invalid_replies_raise(config, view, blocks):
    model = FakeModel(script=["no idea", "still no idea"])

    with pytest.raises(AgentFailed) as failed:
        Chooser(model, config, blocks).run(view)

    assert failed.value.record.attempts == 2
    assert "no JSON object" in failed.value.error


def test_the_record_hashes_the_prompt(config, view, blocks):
    first = Chooser(FakeModel(script=[GOOD]), config, blocks).run(view)
    second = Chooser(FakeModel(script=[GOOD]), config, blocks).run(view)

    assert first.record.prompt_hash == second.record.prompt_hash
    assert len(first.record.prompt_hash) == 64
    assert first.record.prompt_chars > 0
