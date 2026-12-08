"""Schemas for content files and the loader.

Design: a content error fails at load, never mid-game (ADR 0009).
"""

from collections.abc import Mapping, Sequence
from enum import StrEnum
from pathlib import Path
from typing import Any, Self, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from tabletop_gm.core.entity import Entity, PolicyValue
from tabletop_gm.core.state import GameState, StateModuleData
from tabletop_gm.ruleset.commands import CommandFile
from tabletop_gm.ruleset.formula import Difficulty
from tabletop_gm.ruleset.layouts import (
    LayoutError,
    is_template_id,
    place_layouts,
)
from tabletop_gm.ruleset.manifest import Module, declared_keys, load_modules
from tabletop_gm.ruleset.modes import Mode, mode_problems
from tabletop_gm.ruleset.yaml_loader import load_yaml

CIRCUMSTANCE = "circumstance"
"""The label set for how favourable a command's circumstances are."""
ATTITUDE = "attitude"
"""The label set, in order, for how a character feels about others."""


class ContentError(ValueError):
    """A content file does not match its model; the message names it."""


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
        categories: Labels such as "harmful".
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
    """One label in labels.yaml.

    Design: the numbers stay in the ruleset; models see only names and
    descriptions (ADR 0001).

    Attributes:
        description: Shown to models.
        modifier: For choice and category labels: the number the label
            adds; the code that reads it decides what it adds to.
        min: For range labels: the lowest value it covers; None if open.
        max: For range labels: the highest value it covers; None if open.
    """

    model_config = ConfigDict(extra="forbid")

    description: str
    modifier: int | None = None
    min: int | None = None
    max: int | None = None


class LabelType(StrEnum):
    """How a label in a set is picked (ADR 0001 amendment)."""

    CHOICE = "choice"
    """A model chooses it from a menu; each label has a modifier."""
    RANGE = "range"
    """The engine computes it from a number; labels cover ranges."""
    CATEGORY = "category"
    """The engine assigns it by name; a label may have a modifier."""


class Measure(StrEnum):
    """What a range set's ranges are measured in."""

    VALUE = "value"
    PERCENT = "percent"
    """A percentage of a maximum, rounded up."""


class LabelSet(BaseModel):
    """A set of labels of one type.

    Attributes:
        type: How its labels are picked.
        measure: For range sets: how values are measured.
        labels: The labels by name, in scale order (range sets: highest
            first).
    """

    model_config = ConfigDict(extra="forbid")

    # Design: `type`, not `kind`, though it shadows a builtin: one word
    # for what an object is (ADR 0030).
    type: LabelType
    measure: Measure | None = None
    labels: dict[str, LabelDef] = Field(min_length=1)

    def problem(self) -> str | None:
        """Describes what is wrong with the set for its type, if anything.

        Returns:
            A sentence, or None if the set is well formed.
        """
        if self.type == LabelType.RANGE:
            if self.measure is None:
                return "a range set needs a `measure`"
            return _threshold_problem(self.labels)
        if self.measure is not None:
            return f"a {self.type} set has no `measure`"
        ranged = [
            n
            for n, d in self.labels.items()
            if d.min is not None or d.max is not None
        ]
        if ranged:
            return f"a {self.type} set has no `min` or `max`; {ranged} do"
        if self.type == LabelType.CHOICE:
            bare = [n for n, d in self.labels.items() if d.modifier is None]
            if bare:
                return f"every label of a choice set needs a modifier; {bare}"
        return None


def _threshold_problem(labels: dict[str, LabelDef]) -> str | None:
    """Describes a gap, overlap or misordering in a range set."""
    entries = list(labels.items())
    for index, (name, label) in enumerate(entries):
        if label.modifier is not None:
            return f"label '{name}' has a modifier, not a range"
        is_first, is_last = index == 0, index == len(entries) - 1
        if label.max is None and not is_first:
            return f"label '{name}' needs a max; only the first may omit it"
        if label.min is None and not is_last:
            return f"label '{name}' needs a min; only the last may omit it"
        if (
            label.min is not None
            and label.max is not None
            and label.min > label.max
        ):
            return f"label '{name}' has min above max"
        if not is_first:
            above_name, above = entries[index - 1]
            assert above.min is not None and label.max is not None
            if label.max >= above.min:
                return f"labels '{above_name}' and '{name}' overlap"
            if label.max + 1 < above.min:
                return f"there is a gap between '{name}' and '{above_name}'"
    return None


class ProficiencyBand(BaseModel):
    """One row of the proficiency table: a range of levels and its bonus.

    Attributes:
        levels: The first and last level of the range, inclusive.
        bonus: The proficiency bonus at those levels.
    """

    model_config = ConfigDict(extra="forbid")

    levels: tuple[int, int]
    bonus: int


class SkillDef(BaseModel):
    """A skill in skills.yaml.

    Attributes:
        ability: The ability the skill uses.
        opposed_by: The ability a target resists it with in opposed checks.
    """

    model_config = ConfigDict(extra="forbid")

    ability: str
    opposed_by: str


class RulesetInfo(BaseModel):
    """A ruleset's ruleset.yaml.

    Attributes:
        id: The ruleset's id, named by worlds.
        version: Stamped on events.
        proficiency: The proficiency bonus by level, lowest levels first,
            with no gaps (ADR 0021).
        default_speed: Feet a character moves in a turn unless its `speed`
            attribute says otherwise (ADR 0029).
        default_reach: How close, in feet, a melee attack must be unless
            the weapon's `reach` says otherwise; also unarmed (ADR 0029).
        join_distance: How close, in feet, a hostile character that can see
            a participant must be to take part in a fight (ADR 0024).
        modules: The feature modules it uses; only these are imported, and
            their content loaded (ADR 0038).
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    version: str
    proficiency: list[ProficiencyBand] = Field(min_length=1)
    default_speed: int = Field(gt=0, multiple_of=5)
    default_reach: int = Field(gt=0, multiple_of=5)
    join_distance: int = Field(gt=0, multiple_of=5)
    modules: list[str] = Field(default_factory=list[str])

    @model_validator(mode="after")
    def _check_levels_contiguous(self) -> Self:
        expected = self.proficiency[0].levels[0]
        for band in self.proficiency:
            first, last = band.levels
            if first != expected or last < first:
                raise ValueError(
                    f"proficiency table: levels {list(band.levels)} should "
                    f"start at {expected} and not end before they start"
                )
            expected = last + 1
        return self

    @property
    def levels(self) -> range:
        """Every level the proficiency table covers."""
        return range(
            self.proficiency[0].levels[0], self.proficiency[-1].levels[1] + 1
        )


class LoadedCommand(BaseModel):
    """A command plus the file it came from, for error messages.

    Attributes:
        command: The command.
        path: Its file.
    """

    command: CommandFile
    path: Path


class Ruleset(RulesetInfo):
    """A ruleset: its ruleset.yaml plus abilities, skills, tags and labels.

    Attributes:
        abilities: Ability names every character needs.
        skills: Skill definitions by name.
        tags: Tag definitions by name.
        labels: Label sets by name.
        difficulty: The check difficulty formulas, if the ruleset has
            difficulty.yaml.
        commands: Commands by name, from commands/*.yaml.
        modes: Turn modes by name, from modes.yaml (ADR 0032).
    """

    abilities: list[str]
    skills: dict[str, SkillDef] = Field(default_factory=dict[str, SkillDef])
    tags: dict[str, TagDef]
    labels: dict[str, LabelSet] = Field(default_factory=dict[str, LabelSet])
    difficulty: Difficulty | None = None
    commands: dict[str, LoadedCommand] = Field(
        default_factory=dict[str, LoadedCommand]
    )
    modes: dict[str, Mode]

    @model_validator(mode="after")
    def _check_modes(self) -> Self:
        problems = mode_problems(self.modes)
        if problems:
            raise ValueError("; ".join(problems))
        return self

    @model_validator(mode="after")
    def _check_label_sets(self) -> Self:
        for name, label_set in self.labels.items():
            problem = label_set.problem()
            if problem is not None:
                raise ValueError(f"label set '{name}': {problem}")
        return self

    def label_set(self, name: str) -> list[str]:
        """Returns the labels of one set, in order.

        Args:
            name: The set, e.g. "attitude".

        Returns:
            Its labels, or an empty list if the ruleset has no such set.
        """
        found = self.labels.get(name)
        return list(found.labels) if found is not None else []


class WorldInfo(BaseModel):
    """A world's world.yaml."""

    model_config = ConfigDict(extra="forbid")

    id: str
    version: str
    ruleset: str
    intro: str = ""
    goal: str = ""


class LoadedEntity(BaseModel):
    """An entity plus the file it came from, so errors can name the file.

    Attributes:
        entity: The entity, placed if a layout placed it.
        path: Its own file; for a template copy, the file of the location
            whose layout made it.
        placed_by: The location whose layout placed or made it, if any.
        copy_of: For a template copy, the template's id.
    """

    entity: Entity
    path: Path
    placed_by: str | None = None
    copy_of: str | None = None


def _has_key(data: object, key: str) -> bool:
    """Whether raw YAML is a mapping with this key."""
    return isinstance(data, dict) and key in cast(dict[str, Any], data)


MODULE_DATA = "module_data"
"""The entity field the loader routes module fields into (ADR 0038)."""


def _without_position(schema: dict[str, Any]) -> None:
    """Leaves `position` and the module-data slot out of the file schema.

    Authors write module fields flat, so the slot itself is never written.
    """
    properties = schema.get("properties")
    if isinstance(properties, dict):
        for name in ("position", MODULE_DATA):
            cast(dict[str, Any], properties).pop(name, None)


class EntityFile(Entity):
    """A file in a world's entities/ folder.

    Design: a file has no `position`; where things start is the job of
    their location's layout (ADR 0031).
    """

    model_config = ConfigDict(json_schema_extra=_without_position)

    @model_validator(mode="before")
    @classmethod
    def _no_position(cls, data: Any) -> Any:
        # Any: raw YAML, checked by the fields after this runs.
        if _has_key(data, "position"):
            raise ValueError(
                "an entity file has no `position`; place it in its "
                "location's `layout` (ADR 0031)"
            )
        return data


class TemplateFile(EntityFile):
    """A file in content/templates/ or a world's templates/ folder.

    A reusable entity definition placed by layouts; its id starts with
    "tpl." (ADR 0031).
    """

    @model_validator(mode="after")
    def _template_id(self) -> Self:
        if not is_template_id(self.id):
            raise ValueError(f"template id '{self.id}' must start with 'tpl.'")
        return self


class World(BaseModel):
    """A loaded world.

    Attributes:
        info: Its world.yaml.
        entities: Its entities and their files, after layouts are applied:
            the unique entities, then the template copies.
        templates: The templates it may place, by id.
        policies: World default policies from the optional policies.yaml.
        module_state: Each listed module's starting state, by module name,
            as its `load_state` read it (ADR 0038 amendment).
        folder: The folder it was loaded from, for files its entities
            name, such as persona cards; None if built in code.
    """

    info: WorldInfo
    entities: list[LoadedEntity]
    templates: dict[str, LoadedEntity] = Field(
        default_factory=dict[str, LoadedEntity]
    )
    policies: dict[str, PolicyValue] = Field(
        default_factory=dict[str, PolicyValue]
    )
    module_state: StateModuleData = Field(default_factory=dict[str, BaseModel])
    folder: Path | None = None


# Design: each content file is validated by one model, and that model is the
# contract, exported as JSON Schema for editors (ADR 0020).
RULESET_FILES: dict[str, TypeAdapter[Any]] = {
    "ruleset": TypeAdapter(RulesetInfo),
    "abilities": TypeAdapter(list[str]),
    "skills": TypeAdapter(dict[str, SkillDef]),
    "tags": TypeAdapter(dict[str, TagDef]),
    "labels": TypeAdapter(dict[str, LabelSet]),
    "difficulty": TypeAdapter(Difficulty),
    "modes": TypeAdapter(dict[str, Mode]),
}
"""The model of each file in a ruleset folder, by file name without .yaml."""

COMMAND_FILE: TypeAdapter[CommandFile] = TypeAdapter(CommandFile)
"""The model of each file in a ruleset's commands/ folder."""
COMMANDS_FOLDER = "commands"
MODULES_FOLDER = "modules"
"""Where modules keep their content: content/modules/<name>/ (ADR 0038)."""

WORLD_FILES: dict[str, TypeAdapter[Any]] = {
    "world": TypeAdapter(WorldInfo),
    "entity": TypeAdapter(EntityFile),
    "template": TypeAdapter(TemplateFile),
    "policies": TypeAdapter(dict[str, PolicyValue]),
}
"""The model of each file in a world folder. "entity" is any file in
entities/, "template" any file in templates/."""

TEMPLATES_FOLDER = "templates"
"""Where templates live: in content/ for every world, and in a world."""


def load_ruleset(folder: Path) -> Ruleset:
    """Loads a ruleset folder, validating each file against its model.

    The modules it lists are imported and registered first, so their
    requirement types parse, and each module's commands are loaded from
    content/modules/<name>/ (two levels above the ruleset folder).

    Args:
        folder: For example content/rulesets/basic.

    Returns:
        The validated ruleset.

    Raises:
        ContentError: If a file does not match its model, or two commands
            share a name; names the file.
        ModuleError: If a listed module is missing or lacks a dependency.
    """
    info = validate_file(RULESET_FILES["ruleset"], folder / "ruleset.yaml")
    load_modules(info.modules)
    data: dict[str, Any] = {}
    for name, model in RULESET_FILES.items():
        loaded = validate_file(model, folder / f"{name}.yaml")
        if isinstance(loaded, RulesetInfo):
            data.update(loaded.model_dump())
        else:
            data[name] = loaded
    modules = folder.parent.parent / MODULES_FOLDER
    data["commands"] = _load_commands(
        [folder / COMMANDS_FOLDER]
        + [modules / name / COMMANDS_FOLDER for name in info.modules]
    )
    return Ruleset.model_validate(data)


def _load_commands(folders: list[Path]) -> dict[str, LoadedCommand]:
    commands: dict[str, LoadedCommand] = {}
    paths = [path for f in folders for path in sorted(f.glob("*.yaml"))]
    for path in paths:
        command = validate_file(COMMAND_FILE, path)
        if command.name in commands:
            raise ContentError(
                f"{path}: command '{command.name}' is already defined in "
                f"{commands[command.name].path}"
            )
        commands[command.name] = LoadedCommand(command=command, path=path)
    return commands


def validate_file[T](model: TypeAdapter[T], path: Path) -> T:
    """Loads a YAML file and validates it against its model.

    Args:
        model: The file's model.
        path: The file.

    Returns:
        The validated content.

    Raises:
        ContentError: If it does not match; the message names the file.
    """
    return _validate(model, load_yaml(path), path)


def _validate[T](model: TypeAdapter[T], data: Any, path: Path) -> T:
    # Any: raw YAML, checked by the model.
    try:
        return model.validate_python(data)
    except ValidationError as error:
        raise ContentError(f"{path}: {error}") from None


def load_world(folder: Path) -> World:
    """Loads a world folder, placing its locations' layouts.

    Templates come from content/templates/ (two levels above the world
    folder) and from the world's own templates/ folder. The modules its
    ruleset lists are loaded first, and the fields they declare are routed
    from each entity and template file into its module data (ADR 0038).

    Args:
        folder: For example content/worlds/thornfield.

    Returns:
        The validated world.

    Raises:
        ContentError: If a file does not match its model, has a field no
            listed module declares, or two templates share an id; names the
            file.
        ModuleError: If a module its ruleset lists cannot be loaded.
    """
    info = WorldInfo.model_validate(load_yaml(folder / "world.yaml"))
    modules = _modules(folder.parent.parent / "rulesets" / info.ruleset)
    keys = declared_keys(modules)
    files = [
        (_validated(ENTITY_FILE, path, keys), path)
        for path in sorted((folder / "entities").glob("*.yaml"))
    ]
    templates = _load_templates(
        [folder.parent.parent / TEMPLATES_FOLDER, folder / TEMPLATES_FOLDER],
        keys,
    )
    world = World.model_validate(
        {
            "info": info,
            "entities": apply_layouts(files, templates),
            "templates": templates,
            "policies": _load_optional(folder / "policies.yaml", {}),
            "folder": folder,
            "module_state": {
                module.name: module.load_state(folder)
                for module in modules
                if module.load_state is not None
            },
        }
    )
    return world


ENTITY_FILE: TypeAdapter[EntityFile] = TypeAdapter(EntityFile)
TEMPLATE_FILE: TypeAdapter[TemplateFile] = TypeAdapter(TemplateFile)


def _modules(ruleset: Path) -> list[Module]:
    """Loads the modules a world's ruleset lists."""
    info = validate_file(RULESET_FILES["ruleset"], ruleset / "ruleset.yaml")
    return load_modules(info.modules)


def _validated(
    model: TypeAdapter[Any], path: Path, keys: Mapping[str, str]
) -> Entity:
    """Checks a file against its file model, then loads it as an Entity."""
    data = route_module_fields(load_yaml(path), keys, path)
    _validate(model, data, path)
    return Entity.model_validate(data)


def route_module_fields(
    data: Any, keys: Mapping[str, str], path: Path
) -> Any:
    """Moves the flat fields modules declare into the module-data slot.

    Design: the YAML stays flat; each top-level key a listed module declared
    goes to that module's data, and any other unknown key is left for the
    file model to refuse (ADR 0038 amendment).

    Args:
        data: An entity or template file's raw YAML.
        keys: Field name to the listed module that declared it.
        path: The file, for errors.

    Returns:
        The data with those fields under `module_data`, by module.

    Raises:
        ContentError: If the file writes `module_data` itself.
    """
    # Any: raw YAML, checked by the file model after routing.
    if not isinstance(data, dict):
        return data
    fields = cast(dict[str, Any], data)
    if MODULE_DATA in fields:
        raise ContentError(
            f"{path}: write module fields flat, not under `{MODULE_DATA}`"
        )
    routed: dict[str, Any] = {}
    modules: dict[str, dict[str, Any]] = {}
    for key, value in fields.items():
        if key in keys:
            modules.setdefault(keys[key], {})[key] = value
        else:
            routed[key] = value
    if modules:
        routed[MODULE_DATA] = modules
    return routed


def _load_templates(
    folders: list[Path], keys: Mapping[str, str]
) -> dict[str, LoadedEntity]:
    templates: dict[str, LoadedEntity] = {}
    for folder in folders:
        for path in sorted(folder.glob("*.yaml")):
            template = _validated(TEMPLATE_FILE, path, keys)
            if template.id in templates:
                raise ContentError(
                    f"{path}: template '{template.id}' is already defined "
                    f"in {templates[template.id].path}"
                )
            templates[template.id] = LoadedEntity(entity=template, path=path)
    return templates


def apply_layouts(
    files: Sequence[tuple[Entity, Path]], templates: Mapping[str, LoadedEntity]
) -> list[LoadedEntity]:
    """Applies the locations' layouts to a world's entity files (ADR 0031).

    Args:
        files: Each unique entity with its file, in file order.
        templates: The templates the layouts may copy, by id.

    Returns:
        The unique entities, placed where a layout puts them, then the
        template copies; each copy's path is its location's file.

    Raises:
        ContentError: If a placement can't be made, such as a copy whose
            `id` is taken; names the location file.
    """
    location_files = {entity.id: path for entity, path in reversed(files)}
    try:
        placed = place_layouts(
            [entity for entity, _ in files],
            {tid: loaded.entity for tid, loaded in templates.items()},
        )
    except LayoutError as error:
        path = location_files[error.location]
        raise ContentError(f"{path}: {error}") from None
    paths = [path for _, path in files] + [
        location_files[p.placed_by]
        for p in placed[len(files) :]
        if p.placed_by is not None
    ]
    return [
        LoadedEntity(
            entity=p.entity,
            path=path,
            placed_by=p.placed_by,
            copy_of=p.copy_of,
        )
        for p, path in zip(placed, paths, strict=True)
    ]


def _load_optional(path: Path, default: Any) -> Any:
    # Any: optional files are validated by the caller's schema.
    return load_yaml(path) if path.exists() else default


def initial_state(world: World) -> GameState:
    """Builds the state a game in this world starts from.

    Args:
        world: The loaded world.

    Returns:
        Every entity and the modules' starting state, before any command;
        the first command starts freeform play (ADR 0032).
    """
    state = GameState(module_data=dict(world.module_state))
    for loaded in world.entities:
        state.add(loaded.entity)
    return state
