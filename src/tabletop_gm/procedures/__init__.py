"""Procedures: recipes for settling an uncertain action.

Examples: automatic, check, contest, save, attack, progress. Each is one module
registered with `@procedure`. Empty until milestone 2.
"""

from tabletop_gm.procedures.base import (
    PROCEDURES,
    Outcome,
    Procedure,
    procedure,
)

__all__ = ["PROCEDURES", "Outcome", "Procedure", "procedure"]
