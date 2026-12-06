import pytest

from tabletop_gm.agents.reply import ParseError, parse_reply
from tests.unit.agents.conftest import Choice

GOOD = '{"command": "talk", "target": "npc.odo"}'


@pytest.mark.parametrize(
    "text",
    [
        GOOD,
        f"```json\n{GOOD}\n```",
        f"Sure! Here is my choice:\n{GOOD}",
        f"Thinking...\n```\n{GOOD}\n```\nDone.",
    ],
)
def test_wrapped_json_is_found(text):
    assert parse_reply(text, Choice) == Choice(command="talk", target="npc.odo")


@pytest.mark.parametrize(
    ("text", "complaint"),
    [
        ("I would talk to Odo.", "no JSON object"),
        ('{"command": "dance", "target": "npc.odo"}', "command"),
        ('{"command": "talk", "target": "npc.odo", "dc": 15}', "dc"),
        ('{"command": "talk"', "no JSON object"),
    ],
)
def test_the_schema_is_strict(text, complaint):
    result = parse_reply(text, Choice)

    assert isinstance(result, ParseError)
    assert complaint in result.message
