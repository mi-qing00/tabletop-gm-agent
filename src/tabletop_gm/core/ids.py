"""Typed entity ids, so a plain string can't be passed where an entity reference is meant."""

import re
from typing import Annotated, NewType

from pydantic import AfterValidator

EntityId = NewType("EntityId", str)

_ID = re.compile(r"^[a-z]+\.[a-z0-9_]+$")  # kind prefix + name, e.g. "npc.odo", "item.sword"


def _check(value: str) -> str:
    if not _ID.match(value):
        raise ValueError(f"entity id {value!r} must look like 'npc.odo' (lowercase prefix, dot, name)")
    return value


EntityRef = Annotated[str, AfterValidator(_check)]
"""An entity id inside a Pydantic model; validated when content or model output is parsed."""
