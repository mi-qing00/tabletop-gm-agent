"""Schemas for content files and the loader.

Design: a content error fails at load, never mid-game (ADR 0009).
"""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import Entity, PolicyValue
from tabletop_gm.ruleset.yaml_loader import load_yaml

CIRCUMSTANCE = "circumstance"
"""The label set for how favourable an action's circumstances are."""
ATTITUDE = "attitude"
"""The label set, in order, for how a character feels about others."""


class CheckModifier(BaseModel):
    """A circumstance a tag imposes on checks.

    Attributes:
        against_source: The circumstance label for checks made against the
            entity that caused the tag, e.g. "favourable" for charmed.
    """

    model_config = ConfigDict(extra="forbid")

    against_source: str


class TagDef(BaseModel):
    """A tag's definition in tags.yaml.

    Design: tags carry rules, so each fact is stated once (ADR 0012).

    Attributes:
        description: Shown to agents.
        categories: Labels such as "hostile".
        grants_policy: Policies every entity with this tag gets.
        check_modifier: A circumstance applied by procedures.
    """

    model_config = ConfigDict(extra="forbid")

    description: str
    categories: list[str] = Field(default_factory=list[str])
    grants_policy: dict[str, PolicyValue] = Field(
        default_factory=dict[str, PolicyValue]
    )
    check_modifier: CheckModifier | None = None


class LabelDef(BaseModel):
    """One label in labels.yaml. Its numbers arrive in milestone 2."""

    model_config = ConfigDict(extra="forbid")

    description: str


class Ruleset(BaseModel):
    """A ruleset: abilities, tag definitions and label sets.

    Attributes:
        id: The ruleset's id, named by worlds.
        version: Stamped on events.
        abilities: Ability names every character needs.
        tags: Tag definitions by name.
        labels: Label sets by name; each set's labels in scale order.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    version: str
    abilities: list[str]
    tags: dict[str, TagDef]
    labels: dict[str, dict[str, LabelDef]] = Field(
        default_factory=dict[str, dict[str, LabelDef]]
    )

    def label_set(self, name: str) -> list[str]:
        """Returns the labels of one set, in order.

        Args:
            name: The set, e.g. "attitude".

        Returns:
            Its labels, or an empty list if the ruleset has no such set.
        """
        return list(self.labels.get(name, {}))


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
    """A loaded world.

    Attributes:
        info: Its world.yaml.
        entities: Its entities and their files.
        policies: World default policies from the optional policies.yaml.
    """

    info: WorldInfo
    entities: list[LoadedEntity]
    policies: dict[str, PolicyValue] = Field(
        default_factory=dict[str, PolicyValue]
    )


def load_ruleset(folder: Path) -> Ruleset:
    """Loads a ruleset folder.

    Args:
        folder: For example content/rulesets/basic.

    Returns:
        The validated ruleset.
    """
    data: dict[str, Any] = {}
    for name in ("ruleset", "abilities", "tags", "labels"):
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
    policies_file = folder / "policies.yaml"
    # Any: validated by the World schema below.
    policies: Any = {}
    if policies_file.exists():
        policies = load_yaml(policies_file)
    return World(info=info, entities=entities, policies=policies)
