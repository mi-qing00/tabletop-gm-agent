"""Schemas for content files and the loader.

Design: a content error fails at load, never mid-game (ADR 0009).
"""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import Entity
from tabletop_gm.ruleset.yaml_loader import load_yaml


class TagDef(BaseModel):
    """A tag's definition in tags.yaml."""

    model_config = ConfigDict(extra="forbid")

    description: str
    categories: list[str] = Field(default_factory=list[str])


class Ruleset(BaseModel):
    """A ruleset: abilities and tag definitions."""

    model_config = ConfigDict(extra="forbid")

    id: str
    version: str
    abilities: list[str]
    tags: dict[str, TagDef]


class WorldInfo(BaseModel):
    """A world's world.yaml."""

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
    """A loaded world: its info and its entities."""

    info: WorldInfo
    entities: list[LoadedEntity]


def load_ruleset(folder: Path) -> Ruleset:
    """Loads a ruleset folder.

    Args:
        folder: For example content/rulesets/basic.

    Returns:
        The validated ruleset.
    """
    data: dict[str, Any] = {}
    for name in ("ruleset", "abilities", "tags"):
        loaded = load_yaml(folder / f"{name}.yaml")
        data.update(loaded if name == "ruleset" else {name: loaded})
    return Ruleset.model_validate(data)


def load_world(folder: Path) -> World:
    """Loads a world folder.

    Args:
        folder: For example content/worlds/thornfield.

    Returns:
        The validated world.
    """
    info = WorldInfo.model_validate(load_yaml(folder / "world.yaml"))
    entities = [
        LoadedEntity(entity=Entity.model_validate(load_yaml(path)), path=path)
        for path in sorted((folder / "entities").glob("*.yaml"))
    ]
    return World(info=info, entities=entities)
