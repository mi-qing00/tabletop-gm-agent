"""Typed entity ids, and the factory that mints ids for generated entities.

A plain string can't be passed where an entity reference is meant.
"""

import re
from typing import TYPE_CHECKING, Annotated, NewType

from pydantic import AfterValidator

if TYPE_CHECKING:
    # Only for annotations: state imports entity, which imports this module.
    from tabletop_gm.core.state import GameState

EntityId = NewType("EntityId", str)

# Type prefix + name, for example "npc.odo" or "item.sword".
_ID = re.compile(r"^[a-z]+\.[a-z0-9_]+$")
_PREFIX = re.compile(r"^[a-z]+$")
_SEPARATORS = re.compile(r"[\s\-]+")
_NOT_SLUG = re.compile(r"[^a-z0-9_]")
_REPEATED_UNDERSCORES = re.compile(r"_+")


def _check(value: str) -> str:
    if not _ID.match(value):
        raise ValueError(
            f"entity id {value!r} must look like 'npc.odo' "
            "(lowercase prefix, dot, name)"
        )
    return value


EntityRef = Annotated[str, AfterValidator(_check)]
"""An entity id inside a Pydantic model, validated when parsed."""


def slugify(name: str) -> str:
    """Turns a display name into the name part of an id.

    Spaces and hyphens become underscores; anything other than lowercase
    ASCII letters, digits and underscores is dropped.

    Args:
        name: A display name such as "Old Mag".

    Returns:
        The slug, e.g. "old_mag". Empty if nothing usable is left.
    """
    slug = _SEPARATORS.sub("_", name.strip().lower())
    slug = _NOT_SLUG.sub("", slug)
    return _REPEATED_UNDERSCORES.sub("_", slug).strip("_")


class IdFactory:
    """Mints ids for generated entities.

    Design: models never choose ids for new entities; the engine mints them,
    checked against the state, so they cannot collide and replay the same way
    (ADR 0016).
    """

    def mint(self, kind_prefix: str, name: str, state: "GameState") -> str:
        """Returns a new id `<prefix>.<slug>_<n>` not used in `state`.

        Args:
            kind_prefix: Lowercase letters, e.g. "npc".
            name: The display name the slug is made from.
            state: The state the id must be new in.

        Returns:
            The id with the smallest `n >= 1` not yet in the state.

        Raises:
            ValueError: If the prefix is not lowercase letters, or the name
                has no usable characters.
        """
        if not _PREFIX.match(kind_prefix):
            raise ValueError(
                f"id prefix {kind_prefix!r} must be lowercase letters"
            )
        slug = slugify(name)
        if not slug:
            raise ValueError(f"name {name!r} gives an empty id slug")
        n = 1
        while f"{kind_prefix}.{slug}_{n}" in state.entities:
            n += 1
        return f"{kind_prefix}.{slug}_{n}"
