"""Schemas for content files and the loader. A content error fails at load, never mid-game."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import Entity


class TagDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    categories: list[str] = Field(default_factory=list[str])


class Ruleset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    version: str
    abilities: list[str]
    tags: dict[str, TagDef]


class WorldInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    version: str
    ruleset: str
    intro: str = ""
    goal: str = ""


class LoadedEntity(BaseModel):
    """An entity plus the file it came from, so errors can name the file."""

    entity: Entity
    path: Path


class World(BaseModel):
    info: WorldInfo
    entities: list[LoadedEntity]


def read_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def load_ruleset(folder: Path) -> Ruleset:
    data: dict[str, Any] = {}
    for name in ("ruleset", "abilities", "tags"):
        loaded = read_yaml(folder / f"{name}.yaml")
        data.update(loaded if name == "ruleset" else {name: loaded})
    return Ruleset.model_validate(data)


def load_world(folder: Path) -> World:
    info = WorldInfo.model_validate(read_yaml(folder / "world.yaml"))
    entities = [
        LoadedEntity(entity=Entity.model_validate(read_yaml(path)), path=path)
        for path in sorted((folder / "entities").glob("*.yaml"))
    ]
    return World(info=info, entities=entities)
