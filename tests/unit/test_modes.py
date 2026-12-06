"""Modes and who takes part: the T7 acceptance criteria (ADR 0024, 0032)."""

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import DEFEATED, WIELDING
from tabletop_gm.core.space.distance import feet_between
from tabletop_gm.core.space.grid import Grid
from tabletop_gm.core.space.sight import sees
from tabletop_gm.engine import NOT_YOUR_TURN
from tabletop_gm.procedures.participation import would_start_combat
from tabletop_gm.procedures.turns import (
    COMBAT_END,
    COMBAT_START,
    JOINED,
)
from tests.unit.engine_helpers import (
    ENGINE,
    RULESET,
    SPEED,
    arena,
    combat_turn,
    goblin,
    hero_does,
    pillar,
    placed,
)

JOIN_DISTANCE = 30


def test_before_any_command_it_is_the_players_freeform_turn():
    turn = ENGINE.whose_turn(placed((0, 0), (100, 0)))

    assert turn is not None
    assert (turn.actor, turn.mode, turn.round) == ("pc.hero", "freeform", 1)
    assert turn.feet_left is None and turn.actions_left is None


def test_in_freeform_the_player_runs_two_commands_in_one_turn():
    state = placed((40, 0), (115, 0))

    first = hero_does(state, "retreat", away_from="npc.goblin")
    second = hero_does(first.state, "dash")
    goblin_tries = ENGINE.execute(
        second.state,
        "npc.goblin",
        "walk",
        {"toward": "pc.hero"},
        Dice(seed=1),
    )

    assert first.refusal is None and second.refusal is None
    assert second.turn.actor == "pc.hero" and second.turn.mode == "freeform"
    assert second.state.turn_order.order == ("pc.hero",)
    assert goblin_tries.refusal.reason == NOT_YOUR_TURN
    actors = {e.actor for r in (first, second) for e in r.events}
    assert actors == {"pc.hero"}


def test_a_goblin_behind_the_pillar_does_not_start_combat():
    engine, state = arena(pillar(), pc_hero=(30, 5), npc_goblin=(55, 5))
    assert feet_between((30, 5), (55, 5)) <= JOIN_DISTANCE

    result = hero_does(state, "dash", engine=engine)

    assert result.refusal is None
    assert result.state.turn_order.mode == "freeform"


def test_the_walk_stops_where_the_goblin_sees_the_traveler():
    engine, state = arena(pillar(), pc_hero=(30, 5), npc_goblin=(55, 5))

    walked = hero_does(state, "walk", engine=engine, toward="npc.goblin")

    [move] = [e for e in walked.events if e.type == "effect.move"]
    path = [tuple(square) for square in move.data["path"]]
    grid = Grid.build(walked.state, "loc.cave")
    stop = walked.state.get("pc.hero").position
    assert move.data["stopped_short"] is True and path[-1] == stop
    assert sees(walked.state, "npc.goblin", "pc.hero").visible
    assert feet_between(stop, (55, 5)) <= JOIN_DISTANCE
    assert not any(
        would_start_combat(state, RULESET, grid, "pc.hero", square)
        for square in path[:-1]
    )
    types = [e.type for e in walked.events]
    assert types[-2:] == ["initiative", COMBAT_START]
    assert walked.turn.mode == "combat"
    assert set(walked.state.turn_order.order) == {"pc.hero", "npc.goblin"}


def test_a_goblin_that_sees_only_another_goblin_does_not_join():
    # Design: joining anchors on player characters (ADR 0024, T7a); the
    # scout is 45 ft from the hero, so it stays out though it sees the
    # goblin 20 ft away.
    engine, state = arena(
        goblin("npc.scout"),
        pc_hero=(0, 5),
        npc_goblin=(25, 5),
        npc_scout=(45, 5),
    )

    result = hero_does(state, "dash", engine=engine)

    order = set(result.state.turn_order.order)
    assert order == {"pc.hero", "npc.goblin"}


def test_a_hostile_character_attacked_from_60_ft_takes_part():
    # The other goblin is far from everyone, so only the target joins.
    engine, state = arena(
        goblin("npc.scout"),
        pc_hero=(0, 5),
        npc_goblin=(115, 35),
        npc_scout=(60, 5),
    )
    hero = state.get("pc.hero")
    archer = hero.model_copy(
        update={"inventory": (*hero.inventory, "item.bow")}
    ).with_relations(**{WIELDING: "item.bow"})
    state.replace(archer)

    result = hero_does(
        state, "attack", Dice(seed=3), engine=engine, target="npc.scout"
    )

    assert result.refusal is None
    assert set(result.state.turn_order.order) == {"pc.hero", "npc.scout"}


def test_a_character_coming_into_view_joins_at_the_end_of_the_round():
    engine, state = arena(
        pillar(),
        goblin("npc.scout"),
        pc_hero=(30, 5),
        npc_goblin=(10, 5),
        npc_scout=(55, 5),
    )
    state = combat_turn(state, "pc.hero", "npc.goblin")
    assert not sees(state, "npc.scout", "pc.hero").visible

    walked = hero_does(state, "walk", engine=engine, toward="npc.scout")
    assert sees(walked.state, "npc.scout", "pc.hero").visible
    ended = hero_does(walked.state, "end_turn", engine=engine)
    round_over = engine.end_turn(ended.state, Dice(seed=1))

    assert "npc.scout" not in ended.state.turn_order.order
    assert ended.turn.actor == "npc.goblin"
    [joined] = [e for e in round_over.events if e.type == JOINED]
    assert joined.data["joined"] == ["npc.scout"]
    order = round_over.state.turn_order
    assert set(order.order) == {"pc.hero", "npc.goblin", "npc.scout"}
    assert order.round == 2 and "npc.scout" in order.initiative


def test_defeating_the_last_hostile_participant_returns_to_freeform():
    state = combat_turn(placed((0, 0), (5, 0)))
    weak = state.get("npc.goblin").with_attributes(hp=1)
    state.replace(weak)

    # d20 15 hits AC 13; 1d8 shows 8.
    result = hero_does(
        state, "attack", Dice(replay=[15, 8]), target="npc.goblin"
    )

    assert result.state.get("npc.goblin").has_tag(DEFEATED)
    assert result.events[-1].type == COMBAT_END
    assert result.turn.mode == "freeform" and result.turn.actor == "pc.hero"
    assert result.state.turn_order.order == ("pc.hero",)
    assert result.turn.feet_left is None


def test_combat_turns_have_the_modes_budget():
    # Initiative, rolled in id order: goblin 5, hero 15.
    walked = hero_does(
        placed((0, 0), (60, 0)),
        "walk",
        Dice(replay=[5, 15]),
        toward="npc.goblin",
    )

    turn = walked.turn
    assert (turn.mode, turn.actor) == ("combat", "pc.hero")
    assert (turn.feet_left, turn.actions_left) == (SPEED, 1)
