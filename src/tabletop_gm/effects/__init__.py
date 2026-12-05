"""Effect primitives, their registry and the interpreter for effect trees.

Importing this package registers every built-in effect.
"""

from tabletop_gm.effects import damage as damage
from tabletop_gm.effects.base import (
    EFFECTS,
    Applied,
    Effect,
    EffectResult,
    Refusal,
    effect,
)

__all__ = ["EFFECTS", "Applied", "Effect", "EffectResult", "Refusal", "effect"]
