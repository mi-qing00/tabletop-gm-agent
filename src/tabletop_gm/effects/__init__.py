"""Effect primitives, their registry and the interpreter for effect trees.

Importing this package registers every built-in effect.
"""

from tabletop_gm.effects import damage as damage
from tabletop_gm.effects import move as move
from tabletop_gm.effects import pay as pay
from tabletop_gm.effects import remove_tag as remove_tag
from tabletop_gm.effects import set_attribute as set_attribute
from tabletop_gm.effects import set_tag as set_tag
from tabletop_gm.effects import transfer as transfer
from tabletop_gm.effects import wield as wield
from tabletop_gm.effects.base import (
    EFFECTS,
    Applied,
    Effect,
    EffectResult,
    Refusal,
    effect,
)

__all__ = ["EFFECTS", "Applied", "Effect", "EffectResult", "Refusal", "effect"]
