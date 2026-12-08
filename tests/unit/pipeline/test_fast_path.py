"""The fast path (M3 plan, T13)."""

import pytest

from tabletop_gm.briefing.sources import Sources, perspective_of
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import LOCATION, Entity
from tabletop_gm.engine import Engine
from tabletop_gm.pipeline.fast_path import fast_path
from tabletop_gm.ruleset.content import initial_state, load_ruleset, load_world
from tabletop_gm.ruleset.translate import Translator
from tests.agent_helpers import THORNFIELD

PLAYER = "pc.traveler"
SQUARE = "loc.square"


def _sources(goblins: int = 0) -> Sources:
    """The traveler at the start, with goblins added to the square."""
    world = load_world(THORNFIELD)
    ruleset = load_ruleset(THORNFIELD.parent.parent / "rulesets/basic")
    state = initial_state(world)
    for n in range(goblins):
        state.add(
            Entity(
                id=f"npc.g{n}",
                type="character",
                name="the goblin",
                noun="goblin",
                controller="aggressive",
                attributes={"hp": 7, "max_hp": 7, "attitude": "neutral"},
                relations={LOCATION: SQUARE},
                position=(20 + 5 * n, 30),
            )
        )
    began = Engine(ruleset, world).begin(state, Dice(seed=1)).state
    translator = Translator(ruleset)
    return Sources(
        state=began,
        ruleset=ruleset,
        translator=translator,
        view=perspective_of(began, PLAYER, translator),
    )


@pytest.mark.parametrize(
    ("text", "command", "args"),
    [
        ("go east", "go", {"direction": "east"}),
        ("head east", "go", {"direction": "east"}),
        ("buy the sword", "buy", {"item": "item.sword"}),
        ("/buy sword", "buy", {"item": "item.sword"}),
        ("walk to the trader", "walk", {"toward": "npc.odo"}),
        ("Talk to the trader.", "talk", {"target": "npc.odo"}),
    ],
)
def test_an_unambiguous_command_matches(text, command, args):
    got = fast_path(_sources(), text)

    assert got is not None and got.route == "action"
    [step] = got.steps
    assert (step.command, step.args) == (command, args)


def test_attack_goblin_matches_with_one_goblin_in_view():
    got = fast_path(_sources(goblins=1), "/attack goblin")

    assert got is not None
    assert got.steps[0].args == {"target": "npc.g0"}


def test_attack_goblin_goes_to_the_interpreter_with_two_in_view():
    sources = _sources(goblins=2)

    assert fast_path(sources, "attack goblin") is None
    assert fast_path(sources, "attack goblin_2") is not None


@pytest.mark.parametrize(
    "text",
    [
        'say "go east"',
        "“buy the sword”",
        '/talk "hello"',
    ],
)
def test_speech_in_quotes_never_matches(text):
    assert fast_path(_sources(), text) is None


@pytest.mark.parametrize(
    "text",
    [
        "go north",  # no such exit
        "buy the dragon",  # nothing called that
        "attack the sword",  # not a character
        "refuse the trader",  # not for the player
        "dash",  # not in freeform
        "I walk over to the trader and buy the sword",  # not one command
        "",
    ],
)
def test_anything_else_goes_to_the_interpreter(text):
    assert fast_path(_sources(), text) is None
