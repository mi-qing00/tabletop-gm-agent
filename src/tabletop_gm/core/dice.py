"""The only source of randomness in the game.

Design: code never imports `random` outside this module, and every roll is
recorded, so a saved turn replays with exactly the same results (ADR 0006).
"""

import random
from dataclasses import dataclass, field

D20_SIDES = 20


class DiceExhausted(RuntimeError):
    """A replay asked for more rolls than were recorded.

    This means the engine's behaviour changed since the turn was saved.
    """


@dataclass
class Dice:
    """Seeded or replayed dice that record every roll.

    Attributes:
        seed: Seed for live rolls.
        replay: Recorded rolls to reuse instead of rolling.
        rolled: Every value returned so far.
    """

    seed: int | None = None
    replay: list[int] | None = None
    rolled: list[int] = field(default_factory=list[int])

    def __post_init__(self) -> None:
        """Creates the seeded generator."""
        self._rng = random.Random(self.seed)

    def roll(self, sides: int) -> int:
        """Rolls one die and records the result.

        Args:
            sides: Number of faces on the die. Must be at least 1.

        Returns:
            The rolled value, between 1 and `sides`.

        Raises:
            ValueError: If `sides` is less than 1.
            DiceExhausted: If replaying and no recorded rolls are left.
        """
        if sides < 1:
            raise ValueError(f"a die needs at least one side, got {sides}")
        if self.replay is not None:
            if len(self.rolled) >= len(self.replay):
                raise DiceExhausted(
                    f"replay has only {len(self.replay)} recorded rolls"
                )
            value = self.replay[len(self.rolled)]
        else:
            value = self._rng.randint(1, sides)
        self.rolled.append(value)
        return value

    def d20(self) -> int:
        """Rolls a twenty-sided die.

        Returns:
            The rolled value, between 1 and 20.
        """
        return self.roll(D20_SIDES)
