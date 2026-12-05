"""Hostile effects and procedures must name their target `target` (R5)."""

import pytest
from pydantic import BaseModel

from tabletop_gm.effects.base import EFFECTS, Effect, effect
from tabletop_gm.procedures.base import PROCEDURES, Procedure, procedure

HOSTILE = frozenset({"hostile"})


class VictimParams(BaseModel):
    victim: str


def test_a_hostile_effect_without_target_fails_at_registration():
    with pytest.raises(ValueError, match="'curse' is hostile"):

        @effect("curse", categories=HOSTILE)
        class Curse(Effect[VictimParams]):
            Params = VictimParams

    assert "curse" not in EFFECTS


def test_a_hostile_procedure_without_target_fails_at_registration():
    with pytest.raises(ValueError, match="'ambush' is hostile"):

        @procedure("ambush", categories=HOSTILE)
        class Ambush(Procedure[VictimParams]):
            Params = VictimParams

    assert "ambush" not in PROCEDURES


def test_every_built_in_hostile_one_has_a_target():
    hostile = [
        handler.Params
        for registry in (EFFECTS, PROCEDURES)
        for handler in (registry.get(n) for n in registry.names())
        if "hostile" in handler.categories
    ]

    assert hostile
    assert all("target" in params.model_fields for params in hostile)
