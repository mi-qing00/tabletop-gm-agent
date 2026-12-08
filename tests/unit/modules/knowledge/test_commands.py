"""T6: tell, inspect, read, and knowing the price to buy (ADR 0037)."""

from typing import Any

import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.resolution import Verdict
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import COMMAND_REFUSED, CommandResult, Engine
from tabletop_gm.modules.knowledge.effects import REVEALED
from tabletop_gm.modules.knowledge.queries import knows
from tabletop_gm.procedures.triggers import REACTION_QUEUED
from tabletop_gm.ruleset.content import initial_state, load_ruleset
from tests.conftest import ROOT
from tests.unit.ruleset.helpers import character, world

HERE = {"location": "loc.square"}
PRICE = "item.sword.price"
SIXTEEN = 12
"""A seed whose first d20 is 16 and second 9."""


def knowledge(**fields: Any) -> dict[str, Any]:
    return {"module_data": {"knowledge": fields}}


def fact(local: str, reveal: Any) -> dict[str, Any]:
    return {"id": local, "text": f"the {local} one", "reveal": reveal}


def inspect(difficulty: str, skill: str = "investigation") -> dict[str, Any]:
    return {"inspect": {"skill": skill, "difficulty": difficulty}}


def lying(item_id: str, at: list[int], **fields: Any) -> dict[str, Any]:
    """An item on the ground of the square, e.g. a note on a table."""
    return {
        "id": item_id,
        "type": "item",
        "noun": "note",
        "name": item_id,
        "position": at,
        "relations": HERE,
        **fields,
    }


ENTITIES = (
    {
        "id": "loc.square",
        "type": "location",
        "noun": "square",
        "name": "square",
        "size": [100, 20],
    },
    character(
        "pc.hero",
        position=[0, 0],
        relations=HERE,
        inventory=["item.note"],
        attributes={
            "int": 10,
            "wis": 10,
            "coins": 10,
            "hp": 5,
            "max_hp": 5,
        },
    ),
    character(
        "npc.odo",
        noun="trader",
        controller="gm_agent",
        menu=["tell"],
        reacts_to={"addressed": "agent"},
        position=[5, 0],
        relations=HERE,
        inventory=["item.sword"],
        attributes={"coins": 0, "hp": 5, "max_hp": 5},
        **knowledge(facts=[fact("lair", "told"), fact("raids", "never")]),
    ),
    character(
        "npc.far",
        controller="gm_agent",
        menu=[],
        position=[60, 0],
        relations=HERE,
        attributes={"hp": 5, "max_hp": 5},
    ),
    {
        "id": "item.sword",
        "type": "item",
        "noun": "sword",
        "name": "sword",
        "attributes": {"price": 10},
        **knowledge(
            disclose={"price": {"reveal": "told", "known_by": ["npc.odo"]}}
        ),
    },
    {
        "id": "item.note",
        "type": "item",
        "noun": "note",
        "name": "note",
        **knowledge(facts=[fact("words", "read"), fact("seal", "sight")]),
    },
    {
        "id": "feat.statue",
        "type": "feature",
        "noun": "statue",
        "name": "statue",
        "position": [0, 10],
        "relations": HERE,
        **knowledge(
            facts=[
                fact("crack", inspect("easy")),
                fact("rune", inspect("moderate")),
                fact("hollow", inspect("hard")),
            ]
        ),
    },
    {
        "id": "feat.idol",
        "type": "feature",
        "noun": "idol",
        "name": "idol",
        "position": [10, 10],
        "relations": HERE,
        **knowledge(
            facts=[
                fact("glint", inspect("moderate", "perception")),
                fact("seam", inspect("moderate")),
            ]
        ),
    },
    lying("item.letter", [10, 0], **knowledge(facts=[fact("ink", "read")])),
    lying("item.scrap", [0, 5], **knowledge(facts=[fact("map", "read")])),
)


@pytest.fixture
def engine() -> Engine:
    return Engine(
        load_ruleset(ROOT / "content/rulesets/basic"), world(*ENTITIES)
    )


@pytest.fixture
def state(engine) -> GameState:
    """The square, seen, with the turn order started."""
    begun = engine.begin(initial_state(engine.world), Dice(1)).state
    return engine.end_turn(begun, Dice(1)).state


def reveals(result: CommandResult) -> list[tuple[str, str]]:
    return [
        (str(e.data["ref"]), str(e.data["to"]))
        for e in result.events
        if e.type == REVEALED
    ]


def run_command(engine, state, actor, command, seed=1, **args) -> CommandResult:
    return engine.execute(state, actor, command, args, Dice(seed=seed))


def test_buying_before_knowing_the_price_is_refused_and_changes_nothing(
    engine, state
):
    result = run_command(engine, state, "pc.hero", "buy", item="item.sword")

    assert result.refusal is not None
    assert result.refusal.reason == "price_unknown"
    assert result.state.entities == state.entities
    assert result.state.module_data == state.module_data
    # Design: the attempt addresses the seller, so it is recorded and he
    # reacts (ADR 0026 amendment, ADR 0037).
    refused, queued = result.events
    assert refused.type == COMMAND_REFUSED
    assert refused.data == {
        "command": "buy",
        "actor": "pc.hero",
        "reason": "price_unknown",
        "addressee": "npc.odo",
    }
    assert queued.type == REACTION_QUEUED
    assert queued.data["character"] == "npc.odo"


def test_after_odo_tells_the_price_the_same_buy_succeeds(engine, state):
    refused = run_command(engine, state, "pc.hero", "buy", item="item.sword")
    odo_turn = engine.end_turn(refused.state, Dice(1))
    assert engine.whose_turn(odo_turn.state).actor == "npc.odo"

    told = run_command(
        engine, odo_turn.state, "npc.odo", "tell", to="pc.hero", fact=PRICE
    )
    back = engine.end_turn(told.state, Dice(1))
    bought = run_command(
        engine, back.state, "pc.hero", "buy", item="item.sword"
    )

    assert told.refusal is None
    assert reveals(told) == [(PRICE, "pc.hero")]
    assert bought.refusal is None
    assert bought.state.holder_of("item.sword") == "pc.hero"
    assert bought.state.get("npc.odo").number("coins") == 10


@pytest.mark.parametrize(
    ("actor", "args", "reason"),
    [
        (
            "pc.hero",
            {"to": "npc.odo", "fact": "npc.odo.lair"},
            "teller_does_not_know",
        ),
        (
            "pc.hero",
            {"to": "npc.odo", "fact": "npc.odo.nothing"},
            "teller_does_not_know",
        ),
        (
            "pc.hero",
            {"to": "npc.far", "fact": "item.note.seal"},
            "out_of_earshot",
        ),
    ],
)
def test_tell_is_refused_unless_known_and_within_earshot(
    engine, state, actor, args, reason
):
    result = run_command(engine, state, actor, "tell", **args)

    assert result.refusal is not None
    assert result.refusal.reason == reason
    assert result.state.entities == state.entities
    assert result.state.module_data == state.module_data


def test_a_never_fact_cannot_be_told_even_by_its_owner(engine, state):
    refused = run_command(engine, state, "pc.hero", "buy", item="item.sword")
    odo_turn = engine.end_turn(refused.state, Dice(1)).state

    result = run_command(
        engine, odo_turn, "npc.odo", "tell", to="pc.hero", fact="npc.odo.raids"
    )

    assert result.refusal is not None
    assert result.refusal.reason == "never_revealed"


def test_an_inspect_total_of_16_reveals_easy_and_moderate_not_hard(
    engine, state
):
    result = run_command(
        engine, state, "pc.hero", "inspect", seed=SIXTEEN, target="feat.statue"
    )

    [resolution] = result.resolutions
    assert resolution.working is not None
    assert resolution.working.roll.value == 16
    assert resolution.verdict == Verdict.SUCCESS
    assert reveals(result) == [
        ("feat.statue.crack", "pc.hero"),
        ("feat.statue.rune", "pc.hero"),
    ]
    assert not knows(result.state, "pc.hero", "feat.statue.hollow")


def test_inspect_may_be_retried_for_what_is_still_hidden(engine, state):
    first = run_command(
        engine, state, "pc.hero", "inspect", seed=SIXTEEN, target="feat.statue"
    )
    again = run_command(
        engine,
        first.state,
        "pc.hero",
        "inspect",
        seed=SIXTEEN,
        target="feat.statue",
    )

    [resolution] = again.resolutions
    assert again.refusal is None
    assert resolution.verdict == Verdict.FAILURE
    assert reveals(again) == []


def test_reading_a_note_reveals_its_facts_once(engine, state):
    first = run_command(engine, state, "pc.hero", "read", item="item.note")
    again = run_command(
        engine, first.state, "pc.hero", "read", item="item.note"
    )

    assert reveals(first) == [("item.note.words", "pc.hero")]
    assert reveals(again) == []
    [resolution] = again.resolutions
    assert resolution.verdict == Verdict.FAILURE


def test_inspect_rolls_once_per_skill_each_its_own_resolution(engine, state):
    # Perception rolls 16 and beats its moderate 15; investigation rolls
    # 9 and does not, though one roll of 16 would have beaten both.
    result = run_command(
        engine, state, "pc.hero", "inspect", seed=SIXTEEN, target="feat.idol"
    )

    glint, seam = result.resolutions
    assert (glint.procedure, glint.rolls) == ("inspect_skill", (16,))
    assert (seam.procedure, seam.rolls) == ("inspect_skill", (9,))
    assert glint.verdict == Verdict.SUCCESS
    assert seam.verdict == Verdict.FAILURE
    assert glint.working is not None and seam.working is not None
    assert glint.working.roll.working[1].term == "perception (actor)"
    assert seam.working.roll.working[1].term == "investigation (actor)"
    assert [e.effect for e in glint.effects] == ["reveal"]
    assert seam.effects == ()
    types = [e.type for e in result.events]
    assert types.count("resolution") == 2
    assert types.count("resolution_settled") == 2
    assert reveals(result) == [("feat.idol.glint", "pc.hero")]
    assert not knows(result.state, "pc.hero", "feat.idol.seam")


def test_inspect_with_nothing_hidden_is_one_failure_without_a_roll(
    engine, state
):
    result = run_command(engine, state, "pc.hero", "inspect", target="npc.odo")

    [resolution] = result.resolutions
    assert resolution.procedure == "inspect"
    assert resolution.verdict == Verdict.FAILURE
    assert resolution.rolls == ()
    assert resolution.working is None


def test_a_note_10_ft_away_is_out_of_reach(engine, state):
    result = run_command(engine, state, "pc.hero", "read", item="item.letter")

    assert result.refusal is not None
    assert result.refusal.reason == "out_of_reach"
    assert result.state is state


def test_a_note_5_ft_away_can_be_read(engine, state):
    result = run_command(engine, state, "pc.hero", "read", item="item.scrap")

    assert result.refusal is None
    assert reveals(result) == [("item.scrap.map", "pc.hero")]
