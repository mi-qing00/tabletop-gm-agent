"""The whole game state: entities by id, plus the turn counter."""

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import Entity


class UnknownEntity(KeyError):
    pass


class GameState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn: int = 0
    entities: dict[str, Entity] = Field(default_factory=dict[str, Entity])

    def get(self, entity_id: str) -> Entity:
        try:
            return self.entities[entity_id]
        except KeyError:
            raise UnknownEntity(entity_id) from None

    def add(self, entity: Entity) -> None:
        if entity.id in self.entities:
            raise ValueError(f"entity {entity.id} already exists")
        self.entities[entity.id] = entity
