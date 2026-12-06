"""Menus, triggers and reactions: the T8 acceptance criteria (ADR 0033)."""

from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.space.distance import feet_between
from tabletop_gm.core.space.sight import sees
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import DECISION, NOT_ON_MENU, REACTION_REFUSED
from tabletop_gm.pipeline.controllers import behaviour_controllers
from tabletop_gm.pipeline.loop import run
from tabletop_gm.procedures.triggers import REACTION_QUEUED
from tabletop_gm.procedures.turns import COMBAT_START, TURN_START
from tests.stub_agent import gm_controllers
from tests.unit.engine_helpers import (
    HERE,
    RULESET,
    arena,
    combat_turn,
    fighter,
    goblin,
    hero_does,
    pillar,
)

GOBLIN_MENU = ["walk", "attack", "flee", "end_turn"]
WATCHFUL = {"reacts_to": {"harmful_in_view": "join_combat"}}


def odo(response: str = "agent", menu=("talk", "refuse")) -> dict:
    return fighter(
        "npc.odo",
        "gm_agent",
        attributes={"attitude": "friendly"},
        menu=list(menu),
        reacts_to={"addressed": response},
        relations=HERE,
    )


def test_a_goblin_asked_to_buy_is_refused_not_on_its_menu():
    engine, state = arena(
        goblin("npc.scout", menu=GOBLIN_MENU),
        pc_hero=(0, 5),
        npc_scout=(100, 5),
    )

    result = engine.execute(
        state, "npc.scout", "buy", {"item": "item.knife"}, Dice(seed=1)
    )

    assert result.refusal.reason == NOT_ON_MENU
    assert result.state is state


def test_a_player_has_no_menu():
    _, state = arena(pc_hero=(0, 5), npc_goblin=(100, 5))

    result = hero_does(state, "talk", target="npc.goblin")

    assert result.refusal is None


def test_attacking_a_goblin_brings_in_another_that_sees_it():
    # The scout is 60 ft from the hero, too far to join by itself, but it
    # sees its fellow goblin attacked (harmful_in_view: join_combat).
    engine, state = arena(
        goblin("npc.scout", **WATCHFUL),
        pc_hero=(0, 5),
        npc_goblin=(5, 5),
        npc_scout=(60, 5),
    )
    assert sees(state, "npc.scout", "npc.goblin").visible

    result = hero_does(state, "attack", engine=engine, target="npc.goblin")

    order = set(result.state.turn_order.order)
    assert order == {"pc.hero", "npc.goblin", "npc.scout"}
    [start] = [e for e in result.events if e.type == COMBAT_START]
    assert "npc.scout" in start.data["order"]


def test_without_the_trigger_the_far_goblin_stays_out():
    engine, state = arena(
        goblin("npc.scout"),
        pc_hero=(0, 5),
        npc_goblin=(5, 5),
        npc_scout=(60, 5),
    )

    result = hero_does(state, "attack", engine=engine, target="npc.goblin")

    assert "npc.scout" not in result.state.turn_order.order


def test_in_a_fight_a_watching_goblin_joins_at_once():
    engine, state = arena(
        goblin("npc.scout", **WATCHFUL),
        pc_hero=(0, 5),
        npc_goblin=(5, 5),
        npc_scout=(60, 5),
    )
    state = combat_turn(state)

    result = hero_does(state, "attack", engine=engine, target="npc.goblin")

    assert "npc.scout" in result.state.turn_order.order
    assert "npc.scout" in result.state.turn_order.initiative


def test_speaking_to_odo_gives_him_one_reaction_turn_after_the_players():
    engine, state = arena(odo(), pc_hero=(0, 5), npc_odo=(10, 5))

    spoke = hero_does(state, "talk", engine=engine, target="npc.odo")
    again = hero_does(spoke.state, "talk", engine=engine, target="npc.odo")
    ended = engine.end_turn(again.state, Dice(seed=1))

    assert spoke.turn.actor == "pc.hero"
    queued = [e for e in [*spoke.events, *again.events]]
    assert [e.type for e in queued].count(REACTION_QUEUED) == 1
    assert ended.turn.actor == "npc.odo" and ended.turn.round == 1
    [begun] = [e for e in ended.events if e.type == TURN_START]
    assert begun.data["reacting_to"] == "addressed"

    answered = engine.execute(
        ended.state, "npc.odo", "talk", {"target": "pc.hero"}, Dice(seed=1)
    )
    back = engine.end_turn(answered.state, Dice(seed=1))

    assert answered.refusal is None
    assert back.turn.actor == "pc.hero" and back.turn.round == 2


def test_standing_near_odo_gives_him_no_turn():
    engine, state = arena(odo(), pc_hero=(0, 5), npc_odo=(20, 5))

    walked = hero_does(state, "walk", engine=engine, toward="npc.odo")
    ended = engine.end_turn(walked.state, Dice(seed=1))

    assert REACTION_QUEUED not in [e.type for e in walked.events]
    assert ended.turn.actor == "pc.hero" and ended.turn.round == 2


def test_a_scripted_reaction_runs_its_command_without_a_controller():
    engine, state = arena(odo("refuse"), pc_hero=(0, 5), npc_odo=(10, 5))

    spoke = hero_does(state, "talk", engine=engine, target="npc.odo")
    ended = engine.end_turn(spoke.state, Dice(seed=1))

    [decision] = [e for e in ended.events if e.type == DECISION]
    assert decision.data == {
        "actor": "npc.odo",
        "behaviour": "reacts_to.addressed",
        "command": "refuse",
    }
    [refused] = [e for e in ended.events if e.type == "command"]
    assert refused.data["args"] == {"target": "pc.hero", "actor": "npc.odo"}
    assert ended.turn.actor == "pc.hero" and ended.turn.round == 2


def test_a_refused_scripted_reaction_is_kept_with_its_reason():
    # `refuse` is not on this Odo's menu, so his scripted reaction fails.
    engine, state = arena(
        odo("refuse", menu=["talk"]), pc_hero=(0, 5), npc_odo=(10, 5)
    )

    spoke = hero_does(state, "talk", engine=engine, target="npc.odo")
    ended = engine.end_turn(spoke.state, Dice(seed=1))

    [reaction] = ended.reactions
    assert reaction.decided_by == "reacts_to.addressed"
    assert reaction.refusal.reason == NOT_ON_MENU
    [logged] = [e for e in ended.events if e.type == REACTION_REFUSED]
    assert logged.data["actor"] == "npc.odo"
    assert logged.data["reason"] == NOT_ON_MENU
    assert ended.turn.actor == "pc.hero" and ended.turn.round == 2


def test_the_stub_agent_answers_for_odo_in_the_loop():
    engine, state = arena(odo(), pc_hero=(0, 5), npc_odo=(10, 5))
    spoke = hero_does(state, "talk", engine=engine, target="npc.odo")
    ended = engine.end_turn(spoke.state, Dice(seed=1))
    assert ended.turn.actor == "npc.odo"

    ran = run(
        engine,
        ended.state,
        gm_controllers(ended.state, RULESET),
        Dice(seed=1),
        until=lambda s: s.turn_order.current == "pc.hero",
    )

    assert ran.state.turn_order.round == 2


class Waits:
    """A player who ends every turn without acting."""

    decided_by = None

    def choose(self, state: GameState, actor: str) -> CommandChoice | None:
        del state, actor
        return None


def test_aggressive_walks_around_the_pillar_and_attacks_when_adjacent():
    # The straight line from goblin to hero crosses the pillar, though the
    # goblin can see past it.
    block = pillar(at=(40, 10), size=(10, 10))
    engine, state = arena(block, pc_hero=(30, 30), npc_goblin=(65, 5))
    assert sees(state, "npc.goblin", "pc.hero").visible
    state = combat_turn(state, "npc.goblin", "pc.hero")
    controllers = {
        **behaviour_controllers(state, RULESET),
        "pc.hero": Waits(),
    }

    def beside_after_its_turn(s: GameState) -> bool:
        goblin_at = s.get("npc.goblin").position
        return (
            feet_between(goblin_at, (30, 30)) == 5
            and s.turn_order.current == "pc.hero"
        )

    ran = run(
        engine, state, controllers, Dice(seed=3), until=beside_after_its_turn
    )

    pillar_squares = {(x, y) for x in (40, 45) for y in (10, 15)}
    walked = [
        tuple(square)
        for r in ran.results
        for e in r.events
        if e.type == "effect.move"
        for square in e.data["path"]
    ]
    assert walked and not pillar_squares & set(walked)
    attacks = [
        r.resolutions[0].procedure
        for r in ran.results
        if r.decided_by == "aggressive" and r.resolutions
    ]
    assert attacks == ["attack"]


def test_a_gm_character_without_a_menu_may_use_nothing():
    engine, state = arena(
        fighter("npc.mute", "gm_agent", relations=HERE),
        pc_hero=(0, 5),
        npc_mute=(100, 5),
    )

    result = engine.execute(
        state, "npc.mute", "talk", {"target": "pc.hero"}, Dice(seed=1)
    )

    assert result.refusal.reason == NOT_ON_MENU
