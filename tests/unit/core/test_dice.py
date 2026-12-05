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
