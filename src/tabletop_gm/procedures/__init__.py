"""Procedures: recipes for settling an uncertain action.

Examples: automatic, check, contest, save, attack, progress. Each is one module
registered with `@procedure`. Empty until milestone 2.
"""

from tabletop_gm.procedures.base import (
    PROCEDURES,
    Procedure,
    procedure,
)

__all__ = ["PROCEDURES", "Procedure", "procedure"]
