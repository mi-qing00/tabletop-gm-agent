"""The only source of randomness in the game.

Determinism contract: code never imports `random` outside this module (a test checks this).
Every roll is recorded, so a saved turn can be replayed with exactly the same results.
"""

import random
from dataclasses import dataclass, field


class DiceExhausted(RuntimeError):
    """A replay asked for more rolls than were recorded: the engine's behaviour changed."""


@dataclass
class Dice:
    seed: int | None = None
    replay: list[int] | None = None  # recorded rolls to reuse instead of rolling
    rolled: list[int] = field(default_factory=list[int])

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    def roll(self, sides: int) -> int:
        if sides < 1:
            raise ValueError(f"a die needs at least one side, got {sides}")
        if self.replay is not None:
            if len(self.rolled) >= len(self.replay):
                raise DiceExhausted(f"replay has only {len(self.replay)} recorded rolls")
            value = self.replay[len(self.rolled)]
        else:
            value = self._rng.randint(1, sides)
        self.rolled.append(value)
        return value

    def d20(self) -> int:
        return self.roll(20)
