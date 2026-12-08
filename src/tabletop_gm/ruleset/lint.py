"""The content linter: every name in the YAML must refer to something real.

    gm-lint content/        (also runs at game start and in CI)

Prints one line per problem with the file it is in, and exits 1 if there are
any.
"""

import sys
from pathlib import Path

from pydantic import ValidationError

from tabletop_gm.core.entity import (
    AGENT,
    JOIN_COMBAT,
    LOCATION,
    WIELDING,
    Controller,
    EntityType,
)
from tabletop_gm.core.registry import Registry
from tabletop_gm.core.requirements import Requirement, names_in

# Importing the module registers the layout rules (ADR 0031).
from tabletop_gm.ruleset import layout_lint as layout_lint
from tabletop_gm.ruleset.commands import (
    NAME,
    command_bindings,
    params_named,
    requires_problems,
)
from tabletop_gm.ruleset.content import (
    ATTITUDE,
    CIRCUMSTANCE,
    Ruleset,
    World,
    load_ruleset,
    load_world,
)
from tabletop_gm.ruleset.lint_registry import (
    LINT_RULES,
    WARNING,
    LintRule,
    lint_rule,
)
from tabletop_gm.ruleset.persona import persona_path, persona_problems
from tabletop_gm.ruleset.stats import LEVEL

__all__ = ["LINT_RULES", "WARNING", "LintRule", "lint_rule"]


def problems_in(
    ruleset: Ruleset,
    world: World,
    rules: Registry[LintRule] = LINT_RULES,
) -> list[str]:
    """Runs every lint rule on a loaded world.

    Args:
        ruleset: The ruleset the world uses.
        world: The loaded world.
        rules: The rules to run; the shared registry by default.

    Returns:
        One line per problem, naming the file, in rule-name order.
    """
    found: list[str] = []
    for name in rules.names():
        found += rules.get(name)(ruleset, world)
    return found


@lint_rule("duplicate_ids")
def check_duplicate_ids(ruleset: Ruleset, world: World) -> list[str]:
    """Reports an entity id used by more than one file."""
    found: list[str] = []
    ids: dict[str, Path] = {}
    for loaded in world.entities:
        entity, path = loaded.entity, loaded.path
        if entity.id in ids:
            found.append(
                f"{path}: id '{entity.id}' is already used in {ids[entity.id]}"
            )
        ids[entity.id] = path
    return found


@lint_rule("unknown_relation_targets")
def check_relation_targets(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a relation that points to an entity that doesn't exist."""
    ids = {loaded.entity.id for loaded in world.entities}
    return [
        f"{loaded.path}: relation '{relation}' points to unknown entity "
        f"'{target}'"
        for loaded in world.entities
        for relation, target in loaded.entity.relations.items()
        if target not in ids
    ]


@lint_rule("unknown_tags")
def check_tags_defined(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a tag that the ruleset's tags.yaml doesn't define."""
    return [
        f"{loaded.path}: tag '{tag.name}' is not defined in the ruleset's "
        "tags.yaml"
        for loaded in world.entities
        for tag in loaded.entity.tags
        if tag.name not in ruleset.tags
    ]


@lint_rule("character_needs_controller")
def check_characters_controlled(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a character without a controller."""
    return [
        f"{loaded.path}: character '{loaded.entity.id}' needs a controller "
        "(player, or a behaviour or agent)"
        for loaded in world.entities
        if loaded.entity.type == EntityType.CHARACTER
        and loaded.entity.controller is None
    ]


NAMED_BY_NOUN = frozenset(EntityType)
"""The entity types that need a noun: all of them, locations included
(ADR 0037 amendment)."""


@lint_rule("entity_needs_noun")
def check_nouns(ruleset: Ruleset, world: World) -> list[str]:
    """Reports an entity without a noun.

    Design: a core rule, whatever modules the ruleset lists; every such
    entity needs a name before its real one is known (ADR 0038
    amendment). Templates are checked once, not in each copy.
    """
    authored = [
        loaded for loaded in world.entities if loaded.copy_of is None
    ] + list(world.templates.values())
    return [
        f"{loaded.path}: {loaded.entity.type} '{loaded.entity.id}' needs a "
        "`noun`, such as trader, goblin or sword"
        for loaded in authored
        if loaded.entity.type in NAMED_BY_NOUN and loaded.entity.noun is None
    ]


@lint_rule("character_needs_abilities")
def check_character_abilities(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a character missing any of the ruleset's abilities."""
    found: list[str] = []
    for loaded in world.entities:
        entity = loaded.entity
        if entity.type != EntityType.CHARACTER:
            continue
        missing = [a for a in ruleset.abilities if a not in entity.attributes]
        if missing:
            found.append(
                f"{loaded.path}: character '{entity.id}' is missing "
                f"abilities {missing}"
            )
    return found


@lint_rule("controller_only_on_characters")
def check_controller_type(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a controller on something that isn't a character."""
    return [
        f"{loaded.path}: only characters have a controller"
        for loaded in world.entities
        if loaded.entity.type != EntityType.CHARACTER
        and loaded.entity.controller is not None
    ]


@lint_rule("gm_character_needs_menu")
def check_menus_given(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a GM character without a menu.

    Design: an unlimited GM character is never the default (ADR 0033).
    """
    return [
        f"{loaded.path}: '{loaded.entity.id}' is not player-controlled, so "
        "it needs a `menu`"
        for loaded in [*world.entities, *world.templates.values()]
        if loaded.entity.type == EntityType.CHARACTER
        and loaded.entity.controller not in (None, Controller.PLAYER)
        and loaded.entity.menu is None
    ]


@lint_rule("unknown_menu_commands")
def check_menu_commands(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a menu entry or scripted reaction naming no command.

    Entities and templates are both checked (ADR 0033).
    """
    found: list[str] = []
    for loaded in [*world.entities, *world.templates.values()]:
        entity = loaded.entity
        named = [*(entity.menu or ())]
        named += [
            response
            for response in entity.reacts_to.values()
            if response not in (JOIN_COMBAT, AGENT)
        ]
        found += [
            f"{loaded.path}: '{entity.id}' names command "
            f"'{name}', which the ruleset does not have"
            for name in named
            if name not in ruleset.commands
        ]
    return found


@lint_rule("gm_agent_persona")
def check_gm_agent_personas(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a `gm_agent` character without a well-formed persona card.

    Design: a model plays such a character from its card (M3 plan, T11).
    """
    del ruleset
    found: list[str] = []
    for loaded in [*world.entities, *world.templates.values()]:
        entity = loaded.entity
        if entity.controller != Controller.GM_AGENT:
            continue
        path = persona_path(world, entity)
        if entity.persona is None:
            found.append(
                f"{loaded.path}: '{entity.id}' is played by gm_agent and "
                "needs a `persona` card"
            )
        elif path is not None and not path.is_file():
            found.append(
                f"{loaded.path}: persona card '{entity.persona}' of "
                f"'{entity.id}' does not exist"
            )
        elif path is not None:
            text = path.read_text(encoding="utf-8")
            found += [f"{path}: {p}" for p in persona_problems(text)]
    return found


@lint_rule("command_modes")
def check_command_modes(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a command offered in a mode the ruleset does not have."""
    del world
    return [
        f"{loaded.path}: '{loaded.command.name}' is offered in mode "
        f"'{mode}', which modes.yaml does not define"
        for loaded in ruleset.commands.values()
        for mode in loaded.command.modes or ()
        if mode not in ruleset.modes
    ]


@lint_rule("ruleset_mismatch")
def check_ruleset_matches(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a world that names a different ruleset from the loaded one."""
    if world.info.ruleset == ruleset.id:
        return []
    return [
        f"world.yaml: uses ruleset '{world.info.ruleset}', but "
        f"'{ruleset.id}' was loaded"
    ]


@lint_rule("player_controlled_entity")
def check_player_exists(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a world where no entity is controlled by the player."""
    if any(e.entity.controller == Controller.PLAYER for e in world.entities):
        return []
    return ["world: no entity is controlled by the player"]


@lint_rule("check_modifier_labels")
def check_modifier_labels(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a tag whose check_modifier names an unknown circumstance."""
    circumstances = ruleset.label_set(CIRCUMSTANCE)
    return [
        f"tags.yaml: tag '{name}' check_modifier uses "
        f"'{tag.check_modifier.against_source}', which is not a "
        f"{CIRCUMSTANCE} label {circumstances}"
        for name, tag in ruleset.tags.items()
        if tag.check_modifier is not None
        and tag.check_modifier.against_source not in circumstances
    ]


@lint_rule("attitude_on_scale")
def check_attitude_scale(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a character whose attitude is not on the attitude scale."""
    scale = ruleset.label_set(ATTITUDE)
    found: list[str] = []
    for loaded in world.entities:
        entity = loaded.entity
        attitude = entity.attributes.get(ATTITUDE)
        if entity.type != EntityType.CHARACTER or attitude is None:
            continue
        if attitude not in scale:
            found.append(
                f"{loaded.path}: character '{entity.id}' has attitude "
                f"{attitude!r}, which is not on the scale {scale}"
            )
    return found


def _location_ids(world: World) -> set[str]:
    return {
        loaded.entity.id
        for loaded in world.entities
        if loaded.entity.type == EntityType.LOCATION
    }


@lint_rule("exits_lead_to_locations")
def check_exit_targets(ruleset: Ruleset, world: World) -> list[str]:
    """Reports an exit to an unknown entity or to something not a location."""
    ids = {loaded.entity.id for loaded in world.entities}
    locations = _location_ids(world)
    found: list[str] = []
    for loaded in world.entities:
        for direction, way in loaded.entity.exits.items():
            if way.to not in ids:
                found.append(
                    f"{loaded.path}: exit '{direction}' points to unknown "
                    f"entity '{way.to}'"
                )
            elif way.to not in locations:
                found.append(
                    f"{loaded.path}: exit '{direction}' points to "
                    f"'{way.to}', which is not a location"
                )
    return found


@lint_rule("exits_only_on_locations")
def check_exit_owners(ruleset: Ruleset, world: World) -> list[str]:
    """Reports exits on something that isn't a location."""
    return [
        f"{loaded.path}: only locations have exits"
        for loaded in world.entities
        if loaded.entity.exits and loaded.entity.type != EntityType.LOCATION
    ]


@lint_rule("exit_blockers_exist")
def check_exit_blockers(ruleset: Ruleset, world: World) -> list[str]:
    """Reports an exit `blocked_by` an entity that doesn't exist."""
    ids = {loaded.entity.id for loaded in world.entities}
    return [
        f"{loaded.path}: exit '{direction}' is blocked_by unknown entity "
        f"'{way.blocked_by}'"
        for loaded in world.entities
        for direction, way in loaded.entity.exits.items()
        if way.blocked_by is not None and way.blocked_by not in ids
    ]


@lint_rule("exit_requirements")
def check_exit_requirements(ruleset: Ruleset, world: World) -> list[str]:
    """Reports names an exit's `requires` requirement doesn't define."""
    return [
        problem
        for loaded in world.entities
        for direction, way in loaded.entity.exits.items()
        if way.requires is not None
        for problem in requirement_problems(
            way.requires,
            f"{loaded.path}: exit '{direction}'",
            ruleset,
            world,
        )
    ]


@lint_rule("location_is_a_location")
def check_location_targets(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a `location` relation to something that isn't a location."""
    ids = {loaded.entity.id for loaded in world.entities}
    locations = _location_ids(world)
    found: list[str] = []
    for loaded in world.entities:
        target = loaded.entity.relations.get(LOCATION)
        if target is not None and target in ids and target not in locations:
            found.append(
                f"{loaded.path}: location '{target}' is not a location"
            )
    return found


@lint_rule("exits_are_two_way")
def check_exits_two_way(ruleset: Ruleset, world: World) -> list[str]:
    """Warns about an exit with no exit back from where it leads.

    Exits to non-locations are left to `exits_lead_to_locations`.
    """
    exits = {
        loaded.entity.id: {way.to for way in loaded.entity.exits.values()}
        for loaded in world.entities
        if loaded.entity.type == EntityType.LOCATION
    }
    return [
        f"{WARNING}{loaded.path}: exit '{direction}' leads to '{way.to}', "
        f"which has no exit back to '{loaded.entity.id}'"
        for loaded in world.entities
        for direction, way in loaded.entity.exits.items()
        if way.to in exits and loaded.entity.id not in exits[way.to]
    ]


@lint_rule("inventories_hold_items")
def check_inventory_entries(ruleset: Ruleset, world: World) -> list[str]:
    """Reports an inventory entry that isn't a known item."""
    types = {loaded.entity.id: loaded.entity.type for loaded in world.entities}
    return [
        f"{loaded.path}: inventory holds '{item}', which is not an item"
        for loaded in world.entities
        for item in loaded.entity.inventory
        if types.get(item) != EntityType.ITEM
    ]


@lint_rule("items_in_one_place")
def check_items_placed_once(ruleset: Ruleset, world: World) -> list[str]:
    """Reports an item in no place, or in more than one (ADR 0022).

    A place is one character's inventory or one location.
    """
    found: list[str] = []
    for loaded in world.entities:
        item = loaded.entity
        if item.type != EntityType.ITEM:
            continue
        places = [
            f"the inventory of '{other.entity.id}'"
            for other in world.entities
            for held in other.entity.inventory
            if held == item.id
        ]
        location = item.relations.get(LOCATION)
        if location is not None:
            places.append(f"location '{location}'")
        if not places:
            found.append(
                f"{loaded.path}: item '{item.id}' is in no inventory and "
                "no location"
            )
        elif len(places) > 1:
            found.append(
                f"{loaded.path}: item '{item.id}' is in more than one "
                f"place: {', '.join(places)}"
            )
    return found


@lint_rule("wielding_is_carried")
def check_wielding(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a `wielding` relation to an item the wielder doesn't carry."""
    return [
        f"{loaded.path}: '{loaded.entity.id}' wields '{item}', which is not "
        "in its inventory"
        for loaded in world.entities
        if (item := loaded.entity.relations.get(WIELDING)) is not None
        and item not in loaded.entity.inventory
    ]


@lint_rule("known_proficiencies")
def check_proficiencies(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a proficiency in a skill that skills.yaml doesn't define."""
    return [
        f"{loaded.path}: proficiency '{skill}' is not a skill in the "
        "ruleset's skills.yaml"
        for loaded in world.entities
        for skill in loaded.entity.proficiencies
        if skill not in ruleset.skills
    ]


@lint_rule("level_in_table")
def check_levels(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a level outside the ruleset's proficiency table."""
    levels = ruleset.levels
    found: list[str] = []
    for loaded in world.entities:
        level = loaded.entity.attributes.get(LEVEL)
        if level is None:
            continue
        if isinstance(level, bool) or not isinstance(level, int):
            found.append(f"{loaded.path}: level {level!r} is not a number")
        elif level not in levels:
            found.append(
                f"{loaded.path}: level {level} is outside "
                f"{levels.start} to {levels.stop - 1}"
            )
    return found


@lint_rule("skills_use_known_abilities")
def check_skill_abilities(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a skill whose ability or opposing ability is unknown."""
    return [
        f"skills.yaml: skill '{name}' uses unknown ability '{ability}'"
        for name, skill in ruleset.skills.items()
        for ability in (skill.ability, skill.opposed_by)
        if ability not in ruleset.abilities
    ]


@lint_rule("command_bindings")
def check_command_bindings(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a bad binding, or a `requires` entry that is no requirement.

    Design: bindings are structured terms checked before play (ADR 0027).
    """
    found: list[str] = []
    for loaded in ruleset.commands.values():
        command = loaded.command
        for binding in command_bindings(command):
            part = params_named(binding)
            if part.param not in command.params:
                found.append(
                    f"{loaded.path}: binding names parameter "
                    f"'{part.param}', which '{command.name}' does not declare"
                )
            for name in (part.attribute, part.relation):
                if name is not None and not NAME.match(name):
                    found.append(
                        f"{loaded.path}: binding reads '{name}', which is "
                        "not a valid attribute or relation name"
                    )
        found.extend(
            f"{loaded.path}: {problem}"
            for problem in requires_problems(command)
        )
    return found


def requirement_problems(
    requirement: Requirement,
    where: str,
    ruleset: Ruleset,
    world: World,
) -> list[str]:
    """Reports names in a requirement that the content doesn't define.

    Entities, items and tags must exist, and an entity whose attribute a
    requirement tests must have that attribute (ADR 0023).

    Design: requirements are shared by exits, commands and policies, so every
    rule that finds one in content checks it with this function (ADR 0023).

    Args:
        requirement: The requirement to check.
        where: Its file and place, e.g. "gate_road.yaml: exit 'east'".
        ruleset: The ruleset, for tag names.
        world: The world, for entity and item ids.

    Returns:
        One line per problem, starting with `where`.
    """
    entities = {loaded.entity.id: loaded.entity for loaded in world.entities}
    types = {entity_id: entity.type for entity_id, entity in entities.items()}
    names = names_in(requirement)
    found = [
        f"{where}: requirement names unknown entity '{entity}'"
        for entity in sorted(names.entities)
        if entity not in types
    ]
    found += [
        f"{where}: requirement names unknown item '{item}'"
        for item in sorted(names.items)
        if types.get(item) != EntityType.ITEM
    ]
    found += [
        f"{where}: requirement names tag '{tag}', which is not defined in "
        "the ruleset's tags.yaml"
        for tag in sorted(names.tags)
        if tag not in ruleset.tags
    ]
    found += [
        f"{where}: requirement tests '{entity}.{name}', which '{entity}' "
        "does not have"
        for entity, name in sorted(names.attributes)
        if entity in entities and name not in entities[entity].attributes
    ]
    return found


def lint(content: Path) -> list[str]:
    """Lints every world in a content folder.

    Args:
        content: The content folder, holding rulesets/ and worlds/.

    Returns:
        One line per problem, warnings included (they start with
        `WARNING`); empty if the content is clean.
    """
    try:
        world_dirs = sorted(
            p for p in (content / "worlds").iterdir() if p.is_dir()
        )
        found: list[str] = []
        for world_dir in world_dirs:
            world = load_world(world_dir)
            ruleset = load_ruleset(content / "rulesets" / world.info.ruleset)
            found += problems_in(ruleset, world)
        return found
    except ValidationError as error:
        return [f"schema: {error}"]
    except (OSError, ValueError) as error:
        return [f"load: {error}"]


def main(argv: list[str] | None = None) -> int:
    """Runs the linter from the command line.

    Args:
        argv: Arguments; defaults to sys.argv[1:].

    Returns:
        The exit code: 1 if there are problems other than warnings, else 0.
    """
    args = sys.argv[1:] if argv is None else argv
    found = lint(Path(args[0] if args else "content"))
    for line in found:
        print(line)
    errors = [line for line in found if not line.startswith(WARNING)]
    warnings = len(found) - len(errors)
    if errors:
        print(f"{len(errors)} problem(s)")
    elif warnings:
        print(f"content OK ({warnings} warning(s))")
    else:
        print("content OK")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
