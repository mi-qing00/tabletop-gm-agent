"""Knowledge's lint rules (ADR 0037).

Registered by the module and run only for rulesets that list it
(ADR 0038).
"""

from collections.abc import Iterator
from pathlib import Path

from tabletop_gm.core.entity import Entity, EntityType
from tabletop_gm.modules.knowledge.model import (
    NAME,
    NAME_FIELD,
    Disclosure,
    Fact,
    InspectRule,
    KnowledgeState,
    fact_ref,
    knowledge_of,
)
from tabletop_gm.ruleset.content import Ruleset, World

DIFFICULTY = "difficulty"
"""The label set an `inspect` rule's difficulty comes from."""


def _authored(world: World) -> Iterator[tuple[Entity, Path]]:
    """Each entity and template as its file wrote it, with the file."""
    for loaded in world.entities:
        if loaded.copy_of is None:
            yield loaded.entity, loaded.path
    for template in world.templates.values():
        yield template.entity, template.path


def _rules(entity: Entity) -> Iterator[tuple[str, Fact | Disclosure]]:
    """Each fact and disclosed attribute of an entity, by reference."""
    fields = knowledge_of(entity)
    for fact in fields.facts:
        yield fact_ref(entity.id, fact.id), fact
    for attribute, disclosure in fields.disclose.items():
        yield fact_ref(entity.id, attribute), disclosure


def check_fact_ids(ruleset: Ruleset, world: World) -> list[str]:
    """Fact ids are unique: no fact shares a reference with anything.

    An entity's fact may not have the name of an attribute it discloses,
    and a standalone fact may not have the id of an entity or the
    reference of an entity's fact or disclosed attribute.

    Args:
        ruleset: Unused.
        world: The world.

    Returns:
        One line per clash, naming the entity's file.
    """
    found: list[str] = []
    for entity, path in _authored(world):
        fields = knowledge_of(entity)
        found += [
            f"{path}: fact '{fact.id}' has the name of a disclosed attribute"
            for fact in fields.facts
            if fact.id in fields.disclose
        ]
    taken: dict[str, Path] = {}
    for loaded in world.entities:
        taken[loaded.entity.id] = loaded.path
        for ref, _ in _rules(loaded.entity):
            taken[ref] = loaded.path
    state = world.module_state.get(NAME)
    standalone = state.facts if isinstance(state, KnowledgeState) else ()
    found += [
        f"{fact.source or 'facts/'}: standalone fact '{fact.id}' has the "
        f"reference of something in {taken[fact.id]}"
        for fact in standalone
        if fact.id in taken
    ]
    return found


def check_known_by(ruleset: Ruleset, world: World) -> list[str]:
    """`known_by` names other characters of the world.

    The entity a fact is on knows it already, so `known_by` never lists
    it (ADR 0037 amendment).

    Args:
        ruleset: Unused.
        world: The world.

    Returns:
        One line per name that is no character or is the entity itself,
        naming the file.
    """
    characters = {
        e.entity.id
        for e in world.entities
        if e.entity.type == EntityType.CHARACTER
    }
    found: list[str] = []
    for entity, path in _authored(world):
        for ref, rule in _rules(entity):
            for who in rule.known_by:
                if who == entity.id:
                    found.append(
                        f"{path}: '{ref}' lists '{who}' in known_by; an "
                        "entity knows its own facts already"
                    )
                elif who not in characters:
                    found.append(
                        f"{path}: '{ref}' is known by '{who}', which is no "
                        "character"
                    )
    return found


def check_disclosed_attributes(ruleset: Ruleset, world: World) -> list[str]:
    """`disclose` names attributes the entity has, or its name.

    Args:
        ruleset: Unused.
        world: The world.

    Returns:
        One line per missing attribute, naming the file.
    """
    return [
        f"{path}: discloses '{attribute}', which '{entity.id}' does not have"
        for entity, path in _authored(world)
        for attribute in knowledge_of(entity).disclose
        if attribute not in entity.attributes and attribute != NAME_FIELD
    ]


def check_inspect_rules(ruleset: Ruleset, world: World) -> list[str]:
    """An `inspect` rule names a known skill and a difficulty label.

    Args:
        ruleset: The ruleset, for its skills and `difficulty` labels.
        world: The world.

    Returns:
        One line per unknown name, naming the file.
    """
    labels = ruleset.label_set(DIFFICULTY)
    found: list[str] = []
    for entity, path in _authored(world):
        for ref, rule in _rules(entity):
            if not isinstance(rule.reveal, InspectRule):
                continue
            inspect = rule.reveal.inspect
            if inspect.skill not in ruleset.skills:
                found.append(
                    f"{path}: '{ref}' is inspected with '{inspect.skill}', "
                    "which is no skill"
                )
            if inspect.difficulty not in labels:
                found.append(
                    f"{path}: '{ref}' has difficulty '{inspect.difficulty}'"
                    f", which is not a label of '{DIFFICULTY}' {labels}"
                )
    return found
