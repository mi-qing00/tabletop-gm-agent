"""The turn loop and controllers (ADR 0032), on a small world in code."""

import pytest

from tabletop_gm.behaviours import BEHAVIOURS, CommandChoice
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import Controller
from tabletop_gm.core.space.distance import feet_between
from tabletop_gm.engine import DECISION
from tabletop_gm.pipeline.controllers import (
    BehaviourController,
    behaviour_controllers,
)
from tabletop_gm.pipeline.loop import LoopRanOut, NoController, run
from tests.unit.engine_helpers import (
    ENGINE,
    RULESET,
    SPEED,
    hero_does,
    hero_turn,
    placed,
)


def players_turn(state) -> bool:
    turn = ENGINE.whose_turn(state)
    return turn is not None and (
        state.get(turn.actor).controller == Controller.PLAYER
    )


def goblins_turn(hero_at, goblin_at):
    """The state at the start of the goblin's turn in a fight."""
    return hero_does(
        hero_turn(placed(hero_at, goblin_at)), "end_turn"
    ).state


def gm_turns(state, dice):
    controllers = behaviour_controllers(state, RULESET)
    return run(ENGINE, state, controllers, dice, players_turn)


def test_the_goblin_walks_up_attacks_and_its_turn_ends():
    # Goblin walks into reach, then attacks: d20 15 hits, 1d4 shows 3. It
    # has movement left but no action, so it chooses nothing more.
    ran = gm_turns(goblins_turn((0, 0), (20, 0)), Dice(replay=[15, 3]))

    walked, attacked, ended = ran.results
    assert [e.type for e in walked.events][:2] == [DECISION, "command"]
    assert walked.events[0].data["behaviour"] == "aggressive"
    [resolution] = attacked.resolutions
    assert (resolution.procedure, resolution.actor, resolution.verdict) == (
        "attack",
        "npc.goblin",
        "success",
    )
    assert [e.type for e in ended.events] == ["turn.end", "turn.start"]
    assert ran.state.get("pc.hero").number("hp") == 10 - (3 + 2)
    assert ran.state.turn_order.current == "pc.hero"
    assert [r.decided_by for r in ran.results] == [
        "aggressive",
        "aggressive",
        None,
    ]


def test_a_goblin_that_cannot_reach_ends_its_turn_quietly():
    ran = gm_turns(goblins_turn((0, 0), (100, 0)), Dice(seed=1))

    assert [r.refusal for r in ran.results] == [None, None]
    goblin = ran.state.get("npc.goblin").position
    assert feet_between(goblin, (0, 0)) == 100 - SPEED
    assert ran.state.turn_order.current == "pc.hero"


def test_the_loop_does_nothing_on_a_players_turn():
    state = placed((0, 0), (100, 0))

    ran = gm_turns(state, Dice(seed=1))

    assert ran.results == [] and ran.state is state


def test_a_refused_choice_is_returned_and_the_turn_ends(monkeypatch):
    def reckless(state, character, ruleset):
        return CommandChoice(command="attack", args={"target": "pc.hero"})

    monkeypatch.setitem(BEHAVIOURS._items, "aggressive", reckless)
    state = goblins_turn((0, 0), (60, 0))

    refused, ended = gm_turns(state, Dice(seed=1)).results

    assert refused.refusal.reason == "out_of_reach"
    assert refused.decided_by == "aggressive"
    assert refused.state is state and refused.events == []
    assert [e.type for e in ended.events] == ["turn.end", "turn.start"]
    assert ended.turn.actor == "pc.hero"


def test_a_controller_that_is_no_behaviour_gets_none_and_is_reported():
    state = goblins_turn((0, 0), (20, 0))
    odd = state.get("npc.goblin").model_copy(update={"controller": "flappy"})
    state.replace(odd)
    controllers = behaviour_controllers(state, RULESET)

    assert "npc.goblin" not in controllers
    with pytest.raises(NoController, match=r"npc\.goblin \(controller: flappy"):
        run(ENGINE, state, controllers, Dice(seed=1), until=lambda s: False)


def test_a_turn_with_no_controller_fails_loudly():
    state = goblins_turn((0, 0), (20, 0))

    with pytest.raises(NoController, match=r"npc\.goblin"):
        run(ENGINE, state, {}, Dice(seed=1), players_turn)


class Dasher:
    """A player who dashes forever."""

    decided_by = None

    def choose(self, state, actor):
        return CommandChoice(command="dash")


def test_a_loop_that_never_finishes_gives_up():
    state = placed((0, 0), (115, 0))

    with pytest.raises(LoopRanOut):
        run(
            ENGINE,
            state,
            {"pc.hero": Dasher()},
            Dice(seed=1),
            lambda s: False,
            max_steps=5,
        )


def test_a_behaviour_controller_names_its_behaviour():
    controller = BehaviourController("aggressive", RULESET)

    assert controller.decided_by == "aggressive"
    with pytest.raises(ValueError, match="'flappy' is not registered"):
        BehaviourController("flappy", RULESET)


class Steps:
    """A player who makes the given choices in order, then stops."""

    decided_by = None

    def __init__(self, *choices: CommandChoice) -> None:
        self.choices = list(choices)

    def choose(self, state, actor):
        return self.choices.pop(0) if self.choices else None


OUT_OF_REACH = CommandChoice(command="attack", args={"target": "npc.goblin"})
WALK = CommandChoice(command="walk", args={"toward": "npc.goblin"})


def players_choices(state, player: Steps):
    def chosen_all(_state) -> bool:
        return not player.choices

    return run(ENGINE, state, {"pc.hero": player}, Dice(seed=1), chosen_all)


def test_a_refused_player_command_keeps_the_freeform_turn_open():
    state = placed((0, 0), (100, 0))

    refused, walked = players_choices(state, Steps(OUT_OF_REACH, WALK)).results

    assert refused.refusal.reason == "out_of_reach"
    assert refused.turn.actor == "pc.hero" and refused.turn.round == 1
    assert walked.refusal is None
    assert "turn.end" not in [e.type for e in walked.events]
    assert walked.turn.actor == "pc.hero" and walked.turn.round == 1


def test_a_refused_player_command_in_combat_spends_nothing():
    state = hero_turn(placed((0, 0), (60, 0)))

    refused, walked = players_choices(state, Steps(OUT_OF_REACH, WALK)).results

    assert refused.refusal.reason == "out_of_reach"
    assert refused.turn.actor == "pc.hero"
    assert refused.turn.feet_left == SPEED and refused.turn.actions_left == 1
    assert walked.turn.actor == "pc.hero"
    assert walked.turn.feet_left == 0 and walked.turn.actions_left == 1
