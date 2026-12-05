"""Scripted behaviours: how GM-controlled creatures act in combat.

Design: a behaviour is a registered function that picks an authored action
for a creature's turn; content names it with `behaviour:` (ADR 0025).
Importing this package registers every built-in behaviour.
"""

from tabletop_gm.behaviours import aggressive as aggressive
from tabletop_gm.behaviours.base import (
    BEHAVIOURS,
    Behaviour,
    Choice,
    behaviour,
)

__all__ = ["BEHAVIOURS", "Behaviour", "Choice", "behaviour"]
