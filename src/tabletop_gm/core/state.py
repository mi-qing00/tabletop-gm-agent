"""The whole game state: entities, the turn order and the id counters."""

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import LOCATION, Entity
from tabletop_gm.core.turns import TurnOrder


class UnknownEntity(KeyError):
    """No entity with the given id exists in the state."""


class DifferentLocations(ValueError):
    """Two entities are not in one location, so nothing spatial joins them."""


class GameState(BaseModel):
    """Entities by id, the turn order, and the id counters.

    Attributes:
        events_recorded: How many events the game has recorded; the next
            event id follows it (ADR 0030).
        commands_executed: How many commands have been committed; the
            next command id follows it (ADR 0030).
        entities: Every entity, by id.
        turn_order: The mode, the order, the round and whose turn it is;
            None until the first command starts freeform play (ADR 0032).
    """

    model_config = ConfigDict(extra="forbid")

    events_recorded: int = 0
    commands_executed: int = 0
    entities: dict[str, Entity] = Field(default_factory=dict[str, Entity])
    turn_order: TurnOrder | None = None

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
