"""The turn budget in feet and actions, and the turn order (ADR 0024)."""

import copy

import pytest

from tabletop_gm.core.turns import (
    NO_ACTION_LEFT,
    NO_MOVEMENT_LEFT,
    Cost,
    TurnOrder,
    Used,
)

SPEED = 30


def fresh() -> Used:
    return Used(feet_allowed=SPEED)


def test_walking_up_and_attacking_is_one_turn():
    used = fresh().spend(Cost.MOVE, feet=10).spend(Cost.ACTION)

    assert not used.done and used.feet_left == 20
    assert used.spend(Cost.MOVE, feet=20).done


def test_a_second_attack_in_the_same_turn_is_refused():
    used = fresh().spend(Cost.ACTION)

    assert used.refusal(Cost.ACTION) == NO_ACTION_LEFT
    assert not used.done


def test_a_move_with_no_feet_left_is_refused():
    used = fresh().spend(Cost.MOVE, feet=SPEED)

    assert used.refusal(Cost.MOVE) == NO_MOVEMENT_LEFT


def test_movement_may_be_split():
    used = fresh().spend(Cost.MOVE, feet=10).spend(Cost.MOVE, feet=15)

    assert used.refusal(Cost.MOVE) is None and used.feet_left == 5


def test_a_dash_adds_the_speed_again_and_spends_the_action():
    used = fresh().spend(Cost.ACTION, granted=SPEED)

    assert used.feet_left == 60
    assert used.refusal(Cost.ACTION) == NO_ACTION_LEFT
    assert used.spend(Cost.MOVE, feet=60).done


def test_free_commands_cost_nothing():
    used = fresh().spend(Cost.MOVE, feet=5).spend(Cost.ACTION)

    assert used.refusal(Cost.FREE) is None
    assert used.spend(Cost.FREE) == used


def test_a_mode_may_allow_more_than_one_action():
    used = Used(feet_allowed=SPEED, actions_allowed=2).spend(Cost.ACTION)

    assert used.actions_left == 1 and used.refusal(Cost.ACTION) is None


def order() -> TurnOrder:
    return TurnOrder(
        mode="combat",
        order=("a", "b"),
        current="a",
        initiative={"a": 15, "b": 9},
    )


def test_copying_a_state_shares_its_turn_order():
    turns = order()

    assert copy.deepcopy(turns) is turns


def test_initiative_totals_are_read_only_and_dump_as_a_dict():
    turns = order()

    with pytest.raises(TypeError):
        turns.initiative["a"] = 1  # type: ignore[index]
    assert turns.model_dump()["initiative"] == {"a": 15, "b": 9}
