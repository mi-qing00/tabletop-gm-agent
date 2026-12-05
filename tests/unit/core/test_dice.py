import pytest

from tabletop_gm.core.dice import Dice, DiceExhausted


def test_same_seed_same_rolls():
    assert [Dice(seed=7).d20() for _ in range(1)] == [Dice(seed=7).d20()]
    a, b = Dice(seed=7), Dice(seed=7)
    assert [a.d20() for _ in range(5)] == [b.d20() for _ in range(5)]


def test_rolls_are_recorded_and_replayable():
    live = Dice(seed=3)
    rolls = [live.roll(6) for _ in range(4)]
    assert live.rolled == rolls
    replay = Dice(replay=rolls)
    assert [replay.roll(6) for _ in range(4)] == rolls


def test_a_replay_that_needs_more_rolls_fails_loudly():
    with pytest.raises(DiceExhausted):
        Dice(replay=[]).d20()


def test_roll_notation_rolls_each_die_and_adds_the_modifier():
    result = Dice(replay=[3, 5]).roll_notation("2d6+1")

    assert result.dice == (3, 5)
    assert result.modifier == 1
    assert result.total == 9


def test_doubled_dice_roll_twice_as_many_but_keep_the_modifier():
    result = Dice(replay=[1, 2, 3, 4]).roll_notation("2d6-1", double_dice=True)

    assert result.dice == (1, 2, 3, 4)
    assert result.total == 10 - 1


def test_bad_notation_is_an_error():
    for bad in ("d6", "2d", "2x6", "1d8+"):
        with pytest.raises(ValueError, match="bad dice notation"):
            Dice(seed=1).roll_notation(bad)
