"""The engine entry point, on a small state built in code."""

import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import DEFEATED, Tag
from tabletop_gm.effects.tree import parse_tree
from tabletop_gm.engine import NOT_YOUR_TURN, Engine, harmful_targets
from tabletop_gm.ruleset.content import initial_state
from tabletop_gm.ruleset.modes import Mode
from tests.unit.engine_helpers import (
    ENGINE,
    ENTITIES,
    HERE,
    RULESET,
    SPEED,
    arena,
    fighter,
    hero_does,
    hero_turn,
    placed,
)
from tests.unit.ruleset.helpers import world


def test_a_refused_command_returns_the_original_state_and_no_events():
    state = placed((0, 0), (30, 0))

    result = hero_does(state, "attack", target="npc.goblin")

    assert result.refusal is not None
    assert result.refusal.reason == "out_of_reach"
    assert result.state is state
    assert result.events == [] and result.resolutions == []


@pytest.mark.parametrize(
    ("command", "args", "reason"),
    [
        ("dance", {}, "unknown_command"),
        ("attack", {"target": "item.sword"}, "wrong_type"),
        ("attack", {}, "missing_argument"),
    ],
)
def test_refusals_before_anything_runs(command, args, reason):
    state = placed((0, 0), (100, 0))

    result = ENGINE.execute(state, "pc.hero", command, args, Dice(seed=1))

    assert result.refusal.reason == reason
    assert result.state is state


def test_every_event_of_a_command_carries_its_id_and_actor():
    first = hero_does(placed((0, 0), (60, 0)), "walk", toward="npc.goblin")

    assert {(e.command, e.actor) for e in first.events} == {
        ("c1", "pc.hero")
    }
    assert first.events[0].id == "e1"


def test_events_carry_the_round_and_whose_turn_it_is():
    walked = hero_does(
        hero_turn(placed((0, 0), (100, 0))), "walk", toward="npc.goblin"
    )

    assert {(e.round, e.turn_of) for e in walked.events} == {(1, "pc.hero")}


def test_a_walk_beyond_the_speed_moves_30_ft_and_stops_short():
    walked = hero_does(
        hero_turn(placed((0, 0), (50, 0))), "walk", toward="npc.goblin"
    )

    [move] = [e for e in walked.events if e.type == "effect.move"]
    assert move.data["feet"] == SPEED and move.data["stopped_short"] is True
    assert walked.state.get("pc.hero").position == (30, 0)
    assert walked.turn.feet_left == 0 and walked.turn.actions_left == 1


def test_dash_then_walk_covers_60_ft():
    dashed = hero_does(hero_turn(placed((0, 0), (100, 0))), "dash")
    walked = hero_does(dashed.state, "walk", toward="npc.goblin")

    assert walked.refusal is None
    assert walked.state.get("pc.hero").position == (60, 0)


def test_walking_attacking_and_walking_again_is_one_turn():
    state = hero_turn(placed((0, 0), (15, 0)))

    walked = hero_does(state, "walk", toward="npc.goblin")
    attacked = hero_does(
        walked.state, "attack", Dice(replay=[2]), target="npc.goblin"
    )
    retreated = hero_does(attacked.state, "retreat", away_from="npc.goblin")
    again = hero_does(retreated.state, "end_turn")

    assert walked.turn.feet_left == 20
    assert attacked.refusal is None and attacked.turn.actor == "pc.hero"
    [move] = [e for e in retreated.events if e.type == "effect.move"]
    assert move.data["feet"] == 20
    assert retreated.turn.actor == "npc.goblin"
    assert again.refusal.reason == NOT_YOUR_TURN


def test_walking_again_with_no_feet_left_is_refused():
    walked = hero_does(
        hero_turn(placed((0, 0), (100, 0))), "walk", toward="npc.goblin"
    )

    again = hero_does(walked.state, "walk", toward="npc.goblin")

    assert again.refusal.reason == "no_movement_left"
    assert again.state is walked.state


def test_a_second_attack_in_the_same_turn_is_refused():
    state = hero_turn(placed((0, 0), (5, 0)))
    first = hero_does(state, "attack", Dice(replay=[2]), target="npc.goblin")

    second = hero_does(
        first.state, "attack", Dice(replay=[2]), target="npc.goblin"
    )

    assert second.refusal.reason == "no_action_left"


def test_acting_out_of_turn_is_refused():
    state = hero_turn(placed((0, 0), (5, 0)))

    result = ENGINE.execute(
        state, "npc.goblin", "attack", {"target": "pc.hero"}, Dice(seed=1)
    )

    assert result.refusal.reason == NOT_YOUR_TURN


def test_a_defeated_actor_cannot_act():
    state = placed((0, 0), (5, 0))
    state.replace(state.get("pc.hero").with_tags(Tag(name=DEFEATED)))

    result = hero_does(state, "attack", target="npc.goblin")

    assert result.refusal.reason == "actor_defeated"


def test_ending_a_turn_starts_the_next_ones():
    state = hero_turn(placed((0, 0), (20, 0)))

    ended = hero_does(state, "end_turn")
    goblin_ended = ENGINE.end_turn(ended.state, Dice(seed=1))

    assert ended.turn.actor == "npc.goblin" and ended.turn.round == 1
    assert [e.type for e in goblin_ended.events] == ["turn.end", "turn.start"]
    assert goblin_ended.turn.actor == "pc.hero"
    assert goblin_ended.turn.round == 2
    assert goblin_ended.turn.feet_left == SPEED


ODO = fighter(
    "npc.odo",
    "gm",
    attributes={"attitude": "friendly"},
    tags=[{"name": "protected"}],
    relations=HERE,
)


def test_attacking_a_protected_character_is_not_allowed():
    engine, state = arena(ODO, pc_hero=(0, 0), npc_odo=(5, 0))

    result = hero_does(state, "attack", engine=engine, target="npc.odo")

    assert result.refusal.reason == "not_allowed"
    assert result.refusal.details == {"target": "npc.odo", "policy": "harmful"}
    assert result.state is state
    assert result.events == []
    assert result.state.turn_order is None


def test_attacking_a_defeated_creature_is_not_allowed():
    state = placed((0, 0), (5, 0))
    goblin = state.get("npc.goblin")
    state.replace(goblin.model_copy(update={"tags": (Tag(name=DEFEATED),)}))

    result = hero_does(state, "attack", target="npc.goblin")

    assert result.refusal.reason == "not_allowed"
    assert result.state is state
    assert result.events == []


def test_an_entitys_own_policy_can_forbid_harmful_commands():
    goblin = {**ENTITIES[2], "policies": {"harmful": "forbid"}}
    strict = world(*ENTITIES[:2], goblin, *ENTITIES[3:])
    state = initial_state(strict)

    result = Engine(RULESET, strict).execute(
        state, "pc.hero", "attack", {"target": "npc.goblin"}, Dice(seed=1)
    )

    assert result.refusal.reason == "not_allowed"


def test_harmful_targets_include_both_branches_of_a_resolution():
    tree = parse_tree(
        {
            "type": "resolve",
            "procedure": "check",
            "params": {"actor": "pc.hero", "skill": "athletics"},
            "on_success": {
                "type": "effect",
                "effect": "damage",
                "params": {"target": "npc.goblin", "amount": 1},
            },
            "on_failure": {
                "type": "effect",
                "effect": "damage",
                "params": {"target": "npc.odo", "amount": 1},
            },
        }
    )

    assert harmful_targets(tree) == ["npc.goblin", "npc.odo"]


def test_attacking_a_neutral_creature_turns_it_hostile_until_defeated():
    bandit = fighter(
        "npc.bandit",
        "gm",
        attributes={"attitude": "neutral", "hp": 4, "max_hp": 4},
        relations=HERE,
    )
    calm = world(*ENTITIES[:2], *ENTITIES[3:], bandit)
    engine = Engine(RULESET, calm)
    state = initial_state(calm)
    state.replace(state.get("loc.cave").model_copy(update={"size": (20, 20)}))
    for entity_id, at in (("pc.hero", (0, 0)), ("npc.bandit", (5, 0))):
        entity = state.get(entity_id)
        state.replace(entity.model_copy(update={"position": at}))

    # d20 15 hits AC 12 and 1d8 shows 1: 2 damage. Initiative, rolled in
    # id order: bandit 5, hero 10, so the hero goes first.
    first = hero_does(
        state,
        "attack",
        Dice(replay=[15, 1, 5, 10]),
        engine=engine,
        target="npc.bandit",
    )

    assert first.refusal is None
    assert first.state.get("npc.bandit").attributes["attitude"] == "hostile"
    assert first.state.turn_order.order == ("pc.hero", "npc.bandit")
    assert "combat.turned_hostile" in [e.type for e in first.events]

    # 1d8 shows 8: the bandit is defeated and the fight is over.
    second = hero_does(
        first.state,
        "attack",
        Dice(replay=[15, 8]),
        engine=engine,
        target="npc.bandit",
    )

    assert second.state.get("npc.bandit").has_tag(DEFEATED)
    assert second.state.turn_order.mode == "freeform"


def test_a_mode_naming_an_unregistered_order_stops_the_engine():
    # Design: order strategies register from procedures, so the engine,
    # not the loader, checks the names (ADR 0007).
    flappy = Mode(order="flappy", budget="none")
    ruleset = RULESET.model_copy(
        update={"modes": {**RULESET.modes, "freeform": flappy}}
    )

    with pytest.raises(ValueError, match="order 'flappy' is not registered"):
        Engine(ruleset, ENGINE.world)
