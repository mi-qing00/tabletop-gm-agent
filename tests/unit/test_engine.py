"""The engine entry point, on a small state built in code."""

from pathlib import Path

import pytest

from tabletop_gm.behaviours import BEHAVIOURS, Choice
from tabletop_gm.core.combat import Combat
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import DEFEATED, LOCATION, WIELDING, Tag
from tabletop_gm.core.state import Band
from tabletop_gm.effects.tree import parse_tree
from tabletop_gm.engine import DECISION, Engine, harmful_targets
from tabletop_gm.ruleset.commands import CommandFile
from tabletop_gm.ruleset.content import LoadedCommand, TagDef, initial_state
from tests.unit.procedures.helpers import RULES
from tests.unit.ruleset.helpers import world

NOTHING = {"type": "sequence", "steps": []}
COMMANDS = {
    "walk": {
        "cost": "move",
        "params": {"actor": "character", "toward": "entity"},
        "tree": {
            "type": "effect",
            "effect": "move",
            "params": {
                "mover": {"param": "actor"},
                "toward": {"param": "toward"},
            },
        },
    },
    "attack": {
        "cost": "action",
        "params": {"actor": "character", "target": "character"},
        "tree": {
            "type": "resolve",
            "procedure": "attack",
            "params": {
                "actor": {"param": "actor"},
                "target": {"param": "target"},
            },
            "on_success": NOTHING,
            "on_failure": NOTHING,
        },
    },
    "dash": {
        "cost": "action",
        "grants_move": True,
        "params": {"actor": "character"},
        "tree": NOTHING,
    },
    "end_turn": {
        "cost": "free",
        "ends_turn": True,
        "params": {"actor": "character"},
        "tree": NOTHING,
    },
}
TAGS = {
    "defeated": TagDef(description="down", grants_policy={"harmful": "forbid"}),
    "protected": TagDef(
        description="kept safe", grants_policy={"harmful": "forbid"}
    ),
}
RULESET = RULES.model_copy(
    update={
        "tags": TAGS,
        "commands": {
            name: LoadedCommand(
                command=CommandFile.model_validate(
                    {"name": name, "description": name, **data}
                ),
                path=Path(f"{name}.yaml"),
            )
            for name, data in COMMANDS.items()
        }
    }
)
HERE = {LOCATION: "loc.cave"}


def fighter(entity_id: str, controller: str, **fields) -> dict:
    return {
        "id": entity_id,
        "type": "character",
        "name": entity_id,
        "controller": controller,
        "attributes": {
            "str": 12,
            "dex": 14,
            "hp": 10,
            "max_hp": 10,
            "ac": 12,
            "level": 1,
            **fields.pop("attributes", {}),
        },
        **fields,
    }


ENTITIES = (
    {"id": "loc.cave", "type": "location", "name": "cave"},
    fighter(
        "pc.hero",
        "player",
        inventory=["item.sword"],
        relations={**HERE, WIELDING: "item.sword"},
    ),
    fighter(
        "npc.goblin",
        "gm",
        behaviour="aggressive",
        attributes={"attitude": "hostile", "hp": 7, "max_hp": 7, "ac": 13},
        inventory=["item.knife"],
        relations={**HERE, WIELDING: "item.knife"},
    ),
    {
        "id": "item.sword",
        "type": "item",
        "name": "sword",
        "attributes": {"damage": "1d8", "finesse": False},
    },
    {
        "id": "item.knife",
        "type": "item",
        "name": "knife",
        "attributes": {"damage": "1d4", "finesse": True},
    },
)
WORLD = world(*ENTITIES)
ENGINE = Engine(RULESET, WORLD)


def start(band: Band | None = None):
    state = initial_state(WORLD)
    if band is not None:
        state.set_band("pc.hero", "npc.goblin", band)
    return state


def test_a_refused_command_returns_the_original_state_and_no_events():
    state = start()

    result = ENGINE.execute(
        state, "pc.hero", "attack", {"target": "npc.goblin"}, Dice(seed=1)
    )

    assert result.refusal is not None and result.refusal.reason == "not_engaged"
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
    state = start()

    result = ENGINE.execute(state, "pc.hero", command, args, Dice(seed=1))

    assert result.refusal.reason == reason
    assert result.state is state


def test_walking_near_a_hostile_creature_starts_combat():
    result = ENGINE.execute(
        start(), "pc.hero", "walk", {"toward": "npc.goblin"}, Dice(seed=1)
    )

    assert result.refusal is None
    assert result.state.band_between("pc.hero", "npc.goblin") == Band.NEAR
    assert result.state.combat is not None
    assert result.combat.current in ("pc.hero", "npc.goblin")
    assert [e.kind for e in result.events][-2:] == [
        "initiative",
        "combat.start",
    ]


def test_every_event_of_a_command_carries_its_id_and_actor():
    first = ENGINE.execute(
        start(), "pc.hero", "walk", {"toward": "npc.goblin"}, Dice(seed=1)
    )

    assert {(e.command, e.actor) for e in first.events} == {
        ("c1", "pc.hero")
    }
    assert first.events[0].id == "e1"


def hero_first(band: Band):
    """A fight in progress where it is the hero's turn."""
    state = start(band)
    state.combat = Combat(order=("pc.hero", "npc.goblin"), current="pc.hero")
    return state


def test_walking_up_and_attacking_is_one_turn():
    state = hero_first(Band.NEAR)

    walked = ENGINE.execute(
        state, "pc.hero", "walk", {"toward": "npc.goblin"}, Dice(seed=1)
    )
    assert walked.combat.model_dump() == {
        "current": "pc.hero",
        "round": 1,
        "may_move": False,
        "may_act": True,
    }
    attacked = ENGINE.execute(
        walked.state,
        "pc.hero",
        "attack",
        {"target": "npc.goblin"},
        Dice(replay=[2]),
    )

    assert attacked.refusal is None
    assert attacked.combat.current == "npc.goblin"


def test_a_second_attack_in_the_same_turn_is_refused():
    state = hero_first(Band.ENGAGED)
    first = ENGINE.execute(
        state, "pc.hero", "attack", {"target": "npc.goblin"}, Dice(replay=[2])
    )

    second = ENGINE.execute(
        first.state,
        "pc.hero",
        "attack",
        {"target": "npc.goblin"},
        Dice(replay=[2]),
    )

    assert second.refusal.reason == "no_action_left"


def test_dashing_from_far_to_engaged_leaves_no_action():
    state = hero_first(Band.FAR)
    for command, args in (
        ("walk", {"toward": "npc.goblin"}),
        ("dash", {}),
        ("walk", {"toward": "npc.goblin"}),
    ):
        result = ENGINE.execute(state, "pc.hero", command, args, Dice(seed=1))
        assert result.refusal is None, command
        state = result.state

    assert state.band_between("pc.hero", "npc.goblin") == Band.ENGAGED
    assert state.combat.current == "npc.goblin"


def test_acting_out_of_turn_is_refused():
    state = hero_first(Band.ENGAGED)

    result = ENGINE.execute(
        state, "npc.goblin", "attack", {"target": "pc.hero"}, Dice(seed=1)
    )

    assert result.refusal.reason == "not_your_turn"


def test_a_defeated_actor_cannot_act():
    state = start(Band.ENGAGED)
    state.replace(state.get("pc.hero").with_tags(Tag(name=DEFEATED)))

    result = ENGINE.execute(
        state, "pc.hero", "attack", {"target": "npc.goblin"}, Dice(seed=1)
    )

    assert result.refusal.reason == "actor_defeated"


def test_after_the_hero_ends_their_turn_next_turn_runs_the_goblin():
    state = hero_first(Band.NEAR)
    ended = ENGINE.execute(state, "pc.hero", "end_turn", {}, Dice(seed=1))
    assert ended.combat.current == "npc.goblin"

    # Goblin walks to engaged, then attacks: d20 15 hits, 1d4 shows 3.
    results = ENGINE.next_turn(ended.state, Dice(replay=[15, 3]))

    walked, attacked = results
    assert [e.kind for e in walked.events][:2] == [DECISION, "command"]
    assert walked.events[0].data["behaviour"] == "aggressive"
    [resolution] = attacked.resolutions
    assert (resolution.procedure, resolution.actor, resolution.verdict) == (
        "attack",
        "npc.goblin",
        "success",
    )
    final = results[-1].state
    assert final.get("pc.hero").number("hp") == 10 - (3 + 2)
    assert final.combat.current == "pc.hero"


def test_a_creature_that_cannot_reach_ends_its_turn_quietly():
    state = hero_first(Band.FAR)
    ended = ENGINE.execute(state, "pc.hero", "end_turn", {}, Dice(seed=1))

    results = ENGINE.next_turn(ended.state, Dice(seed=1))

    assert [r.refusal for r in results] == [None, None]
    assert [e.kind for e in results[-1].events] == ["turn.end", "combat.turn"]
    assert results[-1].state.band_between("pc.hero", "npc.goblin") == Band.NEAR
    assert results[-1].combat.current == "pc.hero"


def test_next_turn_does_nothing_out_of_combat_or_on_a_players_turn():
    assert ENGINE.next_turn(start(), Dice(seed=1)) == []
    assert ENGINE.next_turn(hero_first(Band.NEAR), Dice(seed=1)) == []


def test_an_unknown_behaviour_fails_when_the_engine_is_built():
    bad = world(
        fighter("pc.hero", "player"),
        fighter("npc.bat", "gm", behaviour="flappy"),
    )

    with pytest.raises(ValueError, match="behaviour 'flappy'"):
        Engine(RULESET, bad)


def test_a_refused_creature_command_is_returned_and_the_turn_ends(
    monkeypatch,
):
    # A behaviour that always attacks, even from far away.
    def reckless(state, creature):
        return Choice(command="attack", args={"target": "pc.hero"})

    monkeypatch.setitem(BEHAVIOURS._items, "aggressive", reckless)
    state = hero_first(Band.FAR)
    ended = ENGINE.execute(state, "pc.hero", "end_turn", {}, Dice(seed=1))

    refused, turn_ended = ENGINE.next_turn(ended.state, Dice(seed=1))

    assert refused.refusal.reason == "not_engaged"
    assert refused.decided_by == "aggressive"
    assert refused.state is ended.state
    assert refused.events == []
    assert turn_ended.refusal is None
    assert [e.kind for e in turn_ended.events] == ["turn.end", "combat.turn"]
    assert turn_ended.combat.current == "pc.hero"


def test_a_creature_command_records_its_behaviour():
    state = hero_first(Band.NEAR)
    ended = ENGINE.execute(state, "pc.hero", "end_turn", {}, Dice(seed=1))

    results = ENGINE.next_turn(ended.state, Dice(replay=[15, 3]))

    assert [r.decided_by for r in results] == ["aggressive", "aggressive"]


ODO = fighter(
    "npc.odo",
    "gm",
    attributes={"attitude": "friendly"},
    tags=[{"name": "protected"}],
    relations=HERE,
)


def with_odo_engaged():
    odo_world = world(*ENTITIES, ODO)
    state = initial_state(odo_world)
    state.set_band("pc.hero", "npc.odo", Band.ENGAGED)
    return Engine(RULESET, odo_world), state


def test_attacking_a_protected_character_is_not_allowed():
    engine, state = with_odo_engaged()

    result = engine.execute(
        state, "pc.hero", "attack", {"target": "npc.odo"}, Dice(seed=1)
    )

    assert result.refusal.reason == "not_allowed"
    assert result.refusal.details == {"target": "npc.odo", "policy": "harmful"}
    assert result.state is state
    assert result.events == []
    assert result.state.combat is None


def test_attacking_a_defeated_creature_is_not_allowed():
    state = start(Band.ENGAGED)
    goblin = state.get("npc.goblin")
    state.replace(goblin.model_copy(update={"tags": (Tag(name=DEFEATED),)}))

    result = ENGINE.execute(
        state, "pc.hero", "attack", {"target": "npc.goblin"}, Dice(seed=1)
    )

    assert result.refusal.reason == "not_allowed"
    assert result.state is state
    assert result.events == []
    assert result.state.combat is None


def test_an_entitys_own_policy_can_forbid_harmful_commands():
    goblin = {**ENTITIES[2], "policies": {"harmful": "forbid"}}
    strict = world(*ENTITIES[:2], goblin, *ENTITIES[3:])
    state = initial_state(strict)
    state.set_band("pc.hero", "npc.goblin", Band.ENGAGED)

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
    state.set_band("pc.hero", "npc.bandit", Band.ENGAGED)

    # d20 15 hits AC 12 and 1d8 shows 1: 2 damage. Initiative, rolled in
    # id order: bandit 5, hero 10, so the hero goes first.
    first = engine.execute(
        state,
        "pc.hero",
        "attack",
        {"target": "npc.bandit"},
        Dice(replay=[15, 1, 5, 10]),
    )

    assert first.refusal is None
    assert first.state.get("npc.bandit").attributes["attitude"] == "hostile"
    assert first.state.combat.order == ("pc.hero", "npc.bandit")
    assert "combat.turned_hostile" in [e.kind for e in first.events]

    # 1d8 shows 8: the bandit is defeated and the fight is over.
    second = engine.execute(
        first.state,
        "pc.hero",
        "attack",
        {"target": "npc.bandit"},
        Dice(replay=[15, 8]),
    )

    assert second.state.get("npc.bandit").has_tag(DEFEATED)
    assert second.state.combat is None
