import pytest
from pydantic import BaseModel

from tabletop_gm.effects.base import EFFECTS, Effect, effect, parameter_schemas


def test_registering_a_name_twice_fails():
    class P(BaseModel):
        pass

    with pytest.raises(ValueError, match="registered twice"):

        @effect("damage")
        class Again(Effect[P]):
            Params = P


def test_every_effect_exports_a_parameter_schema():
    schemas = parameter_schemas()
    assert list(schemas) == EFFECTS.names()
    assert schemas["damage"]["required"] == ["target", "amount"]
