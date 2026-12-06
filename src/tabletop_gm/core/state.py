"""The whole game state: entities, range bands and the turn counter."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.combat import Combat
from tabletop_gm.core.entity import LOCATION, Entity

_PAIR_SEPARATOR = "|"  # never part of an entity id


class UnknownEntity(KeyError):
    """No entity with the given id exists in the state."""


class DifferentLocations(ValueError):
    """Two entities have no range band because they aren't in one location."""


class Band(StrEnum):
    """Rough distance between two entities in the same location.

    Design: space is a location graph with range bands, not a grid, because
    models reason well about labels and badly about coordinates (ADR 0011).
    """

    ENGAGED = "engaged"
    NEAR = "near"
    FAR = "far"


def pair_key(first: str, second: str) -> str:
    """Returns the key of an unordered pair of entity ids.

    Args:
        first: One id.
        second: The other id.

    Returns:
        The same key whichever order the ids are given in.
    """
    return _PAIR_SEPARATOR.join(sorted((first, second)))


# TODO(qing): M2.5 T7 - remove with the bands. Until attack (T6) and the
# combat rules (T7) use distance and sight, they read bands; movement no
# longer sets bands (T5), so a band is read off positions instead. The
# feet match the basic ruleset's distance labels.
_ENGAGED_FEET = 5
_NEAR_FEET = 30


def _band_for(feet: int) -> Band:
    if feet <= _ENGAGED_FEET:
        return Band.ENGAGED
    if feet <= _NEAR_FEET:
        return Band.NEAR
    return Band.FAR


class GameState(BaseModel):
    """Entities by id, range bands, combat, and the id counters.

    Attributes:
        events_recorded: How many events the game has recorded; the next
            event id follows it (ADR 0030).
        commands_executed: How many commands have been committed; the
            next command id follows it (ADR 0030).
        entities: Every entity, by id.
        bands: Range bands by unordered pair (see `pair_key`). A pair with
            no stored band is `far`.
        combat: The fight in progress, if any (ADR 0024).
    """

    model_config = ConfigDict(extra="forbid")

    events_recorded: int = 0
    commands_executed: int = 0
    entities: dict[str, Entity] = Field(default_factory=dict[str, Entity])
    bands: dict[str, Band] = Field(default_factory=dict[str, Band])
    combat: Combat | None = None

    def get(self, entity_id: str) -> Entity:
        """Returns the entity with the given id.

        Args:
            entity_id: The id to look up.

        Returns:
            The entity.

        Raises:
            UnknownEntity: If no entity has this id.
        """
        try:
            return self.entities[entity_id]
        except KeyError:
            raise UnknownEntity(entity_id) from None

    def add(self, entity: Entity) -> None:
        """Adds a new entity.

        Args:
            entity: The entity to add.

        Raises:
            ValueError: If an entity with the same id already exists.
        """
        if entity.id in self.entities:
            raise ValueError(f"entity {entity.id} already exists")
        self.entities[entity.id] = entity

    def replace(self, entity: Entity) -> None:
        """Swaps in a changed copy of an existing entity.

        Design: effects return copies and the interpreter swaps them into the
        turn's working state with this method (ADR 0014).

        Args:
            entity: The new version; its id must already be in the state.

        Raises:
            UnknownEntity: If no entity has this id.
        """
        if entity.id not in self.entities:
            raise UnknownEntity(entity.id)
        self.entities[entity.id] = entity

    def location_of(self, entity_id: str) -> str | None:
        """Returns the id of the location an entity is in.

        Args:
            entity_id: The entity.

        Returns:
            Its `location` relation, or None if it has none.

        Raises:
            UnknownEntity: If no entity has this id.
        """
        return self.get(entity_id).relations.get(LOCATION)

    def holder_of(self, item_id: str) -> str | None:
        """Returns the character whose inventory holds an item.

        Design: an item is in exactly one place, so this one scan answers
        "who holds this?" (ADR 0022).

        Args:
            item_id: The item.

        Returns:
            The holder's id, or None if no inventory holds it.
        """
        for entity in self.entities.values():
            if item_id in entity.inventory:
                return entity.id
        return None

    def where_is(self, item_id: str) -> str | None:
        """Returns where an item is: its holder, or else its location.

        Args:
            item_id: The item.

        Returns:
            The holding character's id, else the item's location, else
            None.

        Raises:
            UnknownEntity: If no entity has this id.
        """
        return self.holder_of(item_id) or self.location_of(item_id)

    def band_between(self, first: str, second: str) -> Band:
        """Returns the range band between two entities in the same location.

        Args:
            first: Id of one entity.
            second: Id of the other entity.

        Returns:
            For two entities with positions, the band their distance falls
            in; otherwise the stored band, or `Band.FAR` when none is
            stored.

        Raises:
            UnknownEntity: If either id is unknown.
            DifferentLocations: If the entities are not in the same location.
        """
        self._ensure_same_location(first, second)
        here, there = self.get(first).position, self.get(second).position
        if here is not None and there is not None:
            return _band_for(
                max(abs(here[0] - there[0]), abs(here[1] - there[1]))
            )
        return self.bands.get(pair_key(first, second), Band.FAR)

    def set_band(self, first: str, second: str, band: Band) -> None:
        """Stores the range band between two entities in the same location.

        Args:
            first: Id of one entity.
            second: Id of the other entity.
            band: The band between them.

        Raises:
            UnknownEntity: If either id is unknown.
            DifferentLocations: If the entities are not in the same location.
        """
        self._ensure_same_location(first, second)
        self.bands[pair_key(first, second)] = band

    def clear_band(self, first: str, second: str) -> None:
        """Forgets the band between two entities, so they are `far` again.

        Unlike `set_band`, this works whatever their locations: it is how a
        band is dropped when one of them leaves.

        Args:
            first: Id of one entity.
            second: Id of the other entity.
        """
        self.bands.pop(pair_key(first, second), None)

    def banded_with(self, entity_id: str) -> list[str]:
        """Returns the ids that have a stored band with an entity.

        Args:
            entity_id: The entity.

        Returns:
            The other entity of every stored pair it is in, sorted.
        """
        others: list[str] = []
        for key in self.bands:
            first, second = key.split(_PAIR_SEPARATOR)
            if entity_id in (first, second):
                others.append(second if first == entity_id else first)
        return sorted(others)

    def _ensure_same_location(self, first: str, second: str) -> None:
        here, there = self.location_of(first), self.location_of(second)
        if here is None or here != there:
            raise DifferentLocations(
                f"{first} is in {here or 'no location'} but {second} is in "
                f"{there or 'no location'}: range bands exist only within "
                "one location"
            )
