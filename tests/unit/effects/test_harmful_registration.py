"""Hostile effects and procedures must name their target `target` (R5)."""

import pytest
from pydantic import BaseModel

from tabletop_gm.effects.base import EFFECTS, Effect, effect
from tabletop_gm.procedures.base import PROCEDURES, Procedure, procedure

HARMFUL = frozenset({"harmful"})


class VictimParams(BaseModel):
    victim: str


def test_a_harmful_effect_without_target_fails_at_registration():
    with pytest.raises(ValueError, match="'curse' is harmful"):

        @effect("curse", categories=HARMFUL)
        class Curse(Effect[VictimParams]):
            Params = VictimParams

    assert "curse" not in EFFECTS


def test_a_harmful_procedure_without_target_fails_at_registration():
    with pytest.raises(ValueError, match="'ambush' is harmful"):

        @procedure("ambush", categories=HARMFUL)
        class Ambush(Procedure[VictimParams]):
            Params = VictimParams

    assert "ambush" not in PROCEDURES


def test_every_built_in_harmful_one_has_a_target():
    harmful = [
        handler.Params
        for registry in (EFFECTS, PROCEDURES)
        for handler in (registry.get(n) for n in registry.names())
        if "harmful" in handler.categories
    ]

    assert harmful
    assert all("target" in params.model_fields for params in harmful)
