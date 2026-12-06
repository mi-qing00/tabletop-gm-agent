"""Procedures: recipes for settling an uncertain command.

Each is one module registered with `@procedure`. Importing this package
registers every built-in procedure.
"""

from tabletop_gm.procedures import attack as attack
from tabletop_gm.procedures import automatic as automatic
from tabletop_gm.procedures import check as check
from tabletop_gm.procedures import initiative as initiative
from tabletop_gm.procedures.base import (
    PROCEDURES,
    Procedure,
    ProcedureTable,
    procedure,
)

__all__ = ["PROCEDURES", "Procedure", "ProcedureTable", "procedure"]
