"""Player turns by mode: per message or until spent (ADR 0032 amendment)."""

from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import Controller as ControlledBy
from tabletop_gm.engine import Engine
from tabletop_gm.modules.knowledge.queries import knows
from tabletop_gm.pipeline.controllers import WAITING, Choice
from tabletop_gm.pipeline.loop import CONTINUES, NEW, run
from tabletop_gm.ruleset.content import initial_state, load_ruleset, load_world
from tests.conftest import ROOT
from tests.stub_agent import gm_controllers
from tests.unit.engine_helpers import ENGINE, RULESET, hero_turn, placed

PRICE = "item.sword.price"


class Message:
    """A player's message: the given choices in order, then nothing."""

    decided_by = None

    def __init__(self, *choices: CommandChoice) -> None:
        self.choices = list(choices)

    def choose(self, state, actor) -> Choice:
        return self.choices.pop(0) if self.choices else None


def thornfield():
    world = load_world(ROOT / "content/worlds/thornfield")
    ruleset = load_ruleset(ROOT / "content/rulesets" / world.info.ruleset)
    engine = Engine(ruleset, world)
    dice = Dice(seed=1)
    state = engine.begin(initial_state(world), dice).state
    return engine, ruleset, state, dice


def send(engine, ruleset, state, dice, *choices):
    player = Message(*choices)
    controllers = {
        **gm_controllers(state, ruleset),
        **{
            e.id: player
            for e in state.entities.values()
            if e.controller == ControlledBy.PLAYER
        },
    }
    return run(engine, state, controllers, dice)


def test_in_freeform_one_command_ends_the_turn_and_reactions_follow():
    engine, ruleset, state, dice = thornfield()
    walked = send(
        engine,
        ruleset,
        state,
        dice,
        CommandChoice(command="walk", args={"toward": "npc.odo"}),
    )
    # The refused buy addresses Odo; it ends nothing, so he has not spoken.
    asked = send(
        engine,
        ruleset,
        walked.state,
        dice,
        CommandChoice(command="buy", args={"item": "item.sword"}),
    )
    talked = send(
        engine,
        ruleset,
        asked.state,
        dice,
        CommandChoice(command="talk", args={"target": "npc.odo"}),
    )

    assert walked.player_turn == NEW
    assert asked.player_turn == CONTINUES
    assert asked.results[-1].refusal is not None
    assert not knows(asked.state, "pc.traveler", PRICE)
    assert talked.player_turn == NEW
    assert [r.decided_by for r in talked.results][-2:] == ["gm_agent", None]
    assert knows(talked.state, "pc.traveler", PRICE)
    assert engine.whose_turn(talked.state).actor == "pc.traveler"


WALK = CommandChoice(command="walk", args={"toward": "npc.goblin"})
ATTACK = CommandChoice(command="attack", args={"target": "npc.goblin"})
OUT_OF_REACH = ATTACK


def test_in_combat_moving_leaves_the_turn_open_for_the_next_message():
    state = hero_turn(placed((0, 0), (20, 0)))

    moved = run(ENGINE, state, {"pc.hero": Message(WALK)}, Dice(seed=1))
    struck = run(
        ENGINE, moved.state, {"pc.hero": Message(ATTACK)}, Dice(replay=[15, 3])
    )

    assert moved.player_turn == CONTINUES
    turn = ENGINE.whose_turn(moved.state)
    assert turn.actor == "pc.hero" and turn.actions_left == 1
    assert struck.player_turn == CONTINUES
    [attacked] = struck.results
    assert attacked.refusal is None and attacked.turn.actions_left == 0
    assert ENGINE.whose_turn(struck.state).actor == "pc.hero"


def test_a_refusal_never_ends_a_freeform_turn():
    state = placed((0, 0), (100, 0))

    ran = run(ENGINE, state, {"pc.hero": Message(OUT_OF_REACH)}, Dice(seed=1))

    [refused] = ran.results
    assert refused.refusal.reason == "out_of_reach"
    assert ran.player_turn == CONTINUES
    assert ENGINE.whose_turn(ran.state) == ENGINE.whose_turn(state)


def test_a_refusal_never_ends_a_combat_turn():
    state = hero_turn(placed((0, 0), (60, 0)))

    ran = run(ENGINE, state, {"pc.hero": Message(OUT_OF_REACH)}, Dice(seed=1))

    [refused] = ran.results
    assert refused.refusal.reason == "out_of_reach"
    assert ran.player_turn == CONTINUES
    assert ENGINE.whose_turn(ran.state) == ENGINE.whose_turn(state)


class Waits:
    """A player who has not answered yet."""

    decided_by = None

    def choose(self, state, actor) -> Choice:
        return WAITING


def test_a_waiting_player_controller_returns_at_once_even_in_freeform():
    state = placed((0, 0), (100, 0))

    ran = run(ENGINE, state, {"pc.hero": Waits()}, Dice(seed=1))

    assert ran.results == [] and ran.state is state
    assert ran.player_turn == CONTINUES


def test_the_freeform_turn_ends_after_a_good_command_even_after_a_refusal():
    state = placed((0, 0), (100, 0))
    talk = CommandChoice(command="talk", args={"target": "npc.goblin"})

    ran = run(
        ENGINE, state, {"pc.hero": Message(OUT_OF_REACH, talk)}, Dice(seed=1)
    )

    refused, talked, ended = ran.results
    assert refused.refusal is not None and talked.refusal is None
    assert "turn.end" in [e.type for e in ended.events]
    assert ran.player_turn == NEW
    assert RULESET.modes["freeform"].player_turn == "per_message"


def test_combat_starting_mid_message_makes_the_players_turn_new():
    # The walk brings the goblin into view; combat starts on its own turn
    # order, so the player's freeform turn is over.
    state = placed((0, 0), (100, 0))

    ran = run(ENGINE, state, {"pc.hero": Message(WALK)}, Dice(seed=1))

    assert ENGINE.whose_turn(ran.state).mode == "combat"
    assert ran.player_turn == NEW
