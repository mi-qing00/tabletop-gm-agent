"""The only source of randomness in the game.

Design: code never imports `random` outside this module, and every roll is
recorded, so a saved command replays with exactly the same results (ADR 0006).
"""

import random
import re
from dataclasses import dataclass, field

D20_SIDES = 20
SEED_BITS = 32
"""Size of a fresh session seed."""

# "2d6+1": count, sides and an optional signed modifier.
_NOTATION = re.compile(r"^(\d+)d(\d+)([+-]\d+)?$")
_DOUBLED = 2


@dataclass(frozen=True)
class NotationRoll:
    """The result of rolling dice notation such as "2d6+1".

    Attributes:
        notation: What was rolled.
        dice: Each die's value, in order.
        modifier: The fixed part, e.g. +1.
        doubled: Whether the number of dice was doubled (a critical hit).
    """

    notation: str
    dice: tuple[int, ...]
    modifier: int
    doubled: bool = False

    @property
    def total(self) -> int:
        """The dice plus the modifier."""
        return sum(self.dice) + self.modifier


def fresh_seed() -> int:
    """Picks a seed for a new session, to be saved so it can be replayed.

    Design: randomness comes only from this module (ADR 0006); a session
    keeps its seed, so a replay rolls the same dice.

    Returns:
        A seed from the operating system's randomness.
    """
    return random.SystemRandom().getrandbits(SEED_BITS)


class DiceExhausted(RuntimeError):
    """A replay asked for more rolls than were recorded.

    This means the engine's behaviour changed since the command was saved.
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

    def roll_notation(
        self, notation: str, *, double_dice: bool = False
    ) -> NotationRoll:
        """Rolls dice notation such as "1d8" or "2d6+1".

        Args:
            notation: Count, "d", sides, then an optional +N or -N.
            double_dice: Roll twice as many dice (the modifier is not
                doubled), as on a critical hit (ADR 0021).

        Returns:
            Each die and the modifier.

        Raises:
            ValueError: If the notation is malformed.
        """
        match = _NOTATION.match(notation.replace(" ", ""))
        if match is None:
            raise ValueError(
                f"bad dice notation {notation!r}; expected e.g. 2d6+1"
            )
        count, sides = int(match[1]), int(match[2])
        if double_dice:
            count *= _DOUBLED
        dice = tuple(self.roll(sides) for _ in range(count))
        return NotationRoll(
            notation=notation,
            dice=dice,
            modifier=int(match[3] or 0),
            doubled=double_dice,
        )
