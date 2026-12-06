"""Scripted behaviours: how GM-controlled creatures act in combat.

Design: a behaviour is a registered function that picks a command
for a creature's turn; content names it with `controller:` (ADR 0032).
Importing this package registers every built-in behaviour.
"""

from tabletop_gm.behaviours import aggressive as aggressive
from tabletop_gm.behaviours.base import (
    BEHAVIOURS,
    Behaviour,
    CommandChoice,
    behaviour,
)

__all__ = ["BEHAVIOURS", "Behaviour", "CommandChoice", "behaviour"]
