"""The whole game state: entities by id, plus the turn counter."""

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import Entity


class UnknownEntity(KeyError):
    """No entity with the given id exists in the state."""


class GameState(BaseModel):
    """Entities by id and the number of the current turn."""

    model_config = ConfigDict(extra="forbid")

    turn: int = 0
    entities: dict[str, Entity] = Field(default_factory=dict[str, Entity])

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
