"""Schemas for content files and the loader.

Design: a content error fails at load, never mid-game (ADR 0009).
"""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from tabletop_gm.core.entity import LOCATION, Entity, PolicyValue
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.state import Band, GameState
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


class RulesetInfo(BaseModel):
    """A ruleset's ruleset.yaml.

    Attributes:
        id: The ruleset's id, named by worlds.
        version: Stamped on events.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    version: str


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


class StartingBand(BaseModel):
    """One entry of bands.yaml: the band between two entities at the start.

    Attributes:
        between: The two entity ids, in any order.
        band: The range band between them.
    """

    model_config = ConfigDict(extra="forbid")

    between: tuple[EntityRef, EntityRef]
    band: Band


class World(BaseModel):
    """A loaded world.

    Attributes:
        info: Its world.yaml.
        entities: Its entities and their files.
        policies: World default policies from the optional policies.yaml.
        bands: Starting range bands from the optional bands.yaml.
    """

    info: WorldInfo
    entities: list[LoadedEntity]
    bands: list[StartingBand] = Field(default_factory=list[StartingBand])
    policies: dict[str, PolicyValue] = Field(
        default_factory=dict[str, PolicyValue]
    )


# Design: each content file is validated by one model, and that model is the
# contract, exported as JSON Schema for editors (ADR 0020).
RULESET_FILES: dict[str, TypeAdapter[Any]] = {
    "ruleset": TypeAdapter(RulesetInfo),
    "abilities": TypeAdapter(list[str]),
    "tags": TypeAdapter(dict[str, TagDef]),
    "labels": TypeAdapter(dict[str, dict[str, LabelDef]]),
}
"""The model of each file in a ruleset folder, by file name without .yaml."""

WORLD_FILES: dict[str, TypeAdapter[Any]] = {
    "world": TypeAdapter(WorldInfo),
    "entity": TypeAdapter(Entity),
    "bands": TypeAdapter(list[StartingBand]),
    "policies": TypeAdapter(dict[str, PolicyValue]),
}
"""The model of each file in a world folder. "entity" is any file in
entities/."""


def load_ruleset(folder: Path) -> Ruleset:
    """Loads a ruleset folder, validating each file against its model.

    Args:
        folder: For example content/rulesets/basic.

    Returns:
        The validated ruleset.
    """
    data: dict[str, Any] = {}
    for name, model in RULESET_FILES.items():
        loaded = model.validate_python(load_yaml(folder / f"{name}.yaml"))
        if isinstance(loaded, RulesetInfo):
            data.update(loaded.model_dump())
        else:
            data[name] = loaded
    return Ruleset.model_validate(data)


def load_world(folder: Path) -> World:
    """Loads a world folder.

    Args:
        folder: For example content/worlds/thornfield.

    Returns:
        The validated world.

    Raises:
        ValueError: If a starting band names an unknown entity or two
            entities in different locations.
    """
    info = WorldInfo.model_validate(load_yaml(folder / "world.yaml"))
    entities = [
        LoadedEntity(entity=Entity.model_validate(load_yaml(path)), path=path)
        for path in sorted((folder / "entities").glob("*.yaml"))
    ]
    world = World.model_validate(
        {
            "info": info,
            "entities": entities,
            "policies": _load_optional(folder / "policies.yaml", {}),
            "bands": _load_optional(folder / "bands.yaml", []),
        }
    )
    _check_bands(world, folder / "bands.yaml")
    return world


def _load_optional(path: Path, default: Any) -> Any:
    # Any: optional files are validated by the caller's schema.
    return load_yaml(path) if path.exists() else default


def _check_bands(world: World, path: Path) -> None:
    locations = {
        loaded.entity.id: loaded.entity.relations.get(LOCATION)
        for loaded in world.entities
    }
    for entry in world.bands:
        first, second = entry.between
        for entity_id in entry.between:
            if entity_id not in locations:
                raise ValueError(f"{path}: unknown entity '{entity_id}'")
        if locations[first] is None or locations[first] != locations[second]:
            raise ValueError(
                f"{path}: '{first}' and '{second}' are not in the same "
                "location, so they have no range band"
            )


def initial_state(world: World) -> GameState:
    """Builds the state a game in this world starts from.

    Args:
        world: The loaded world.

    Returns:
        Turn 0, with every entity and the starting range bands.
    """
    state = GameState()
    for loaded in world.entities:
        state.add(loaded.entity)
    for entry in world.bands:
        state.set_band(*entry.between, entry.band)
    return state
