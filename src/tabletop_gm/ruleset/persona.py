"""Persona cards: how a GM character played by a model talks and wants.

Design: a card is Markdown with fixed sections, read by the roleplay
agent's `persona` block. It holds no secrets: those are facts with
`reveal: never`, which reach the character through `self_knowledge`, so
the knowledge rules stay the one place that says who knows what (M3 plan,
T11; ADR 0037).
"""

from pathlib import Path

from tabletop_gm.core.entity import Entity
from tabletop_gm.ruleset.content import World

PERSONA_SECTIONS = ("Who", "Voice", "Wants", "Fears", "Relationships")
"""Every card's sections, in order."""
HEADING = "## "
"""Starts a section's heading line."""


class BadPersona(ValueError):
    """A persona card is missing or malformed; the message names the file."""


def parse_persona(text: str) -> dict[str, str]:
    """Splits a card into its sections.

    Args:
        text: The card's Markdown.

    Returns:
        Section heading to its text, in file order; text before the first
        heading is ignored.
    """
    sections: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in text.splitlines():
        if line.startswith(HEADING):
            current = sections.setdefault(line[len(HEADING) :].strip(), [])
        elif current is not None:
            current.append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


def persona_problems(text: str) -> list[str]:
    """Reports sections a card lacks, leaves empty or should not have.

    Args:
        text: The card's Markdown.

    Returns:
        One phrase per problem; empty if the card is well formed.
    """
    sections = parse_persona(text)
    found = [
        f"section '{name}' is missing"
        for name in PERSONA_SECTIONS
        if name not in sections
    ]
    found += [
        f"section '{name}' is empty"
        for name in PERSONA_SECTIONS
        if name in sections and not sections[name]
    ]
    found += [
        f"section '{name}' is not one of {list(PERSONA_SECTIONS)}"
        for name in sections
        if name not in PERSONA_SECTIONS
    ]
    return found


def persona_path(world: World, entity: Entity) -> Path | None:
    """Where an entity's card is.

    Args:
        world: The loaded world.
        entity: A character.

    Returns:
        The card's path, or None if it names none or the world was built
        in code.
    """
    if entity.persona is None or world.folder is None:
        return None
    return world.folder / entity.persona


def load_persona(world: World, entity: Entity) -> dict[str, str] | None:
    """Reads a character's persona card.

    Args:
        world: The loaded world.
        entity: The character.

    Returns:
        Its sections, or None if it has no card.

    Raises:
        BadPersona: If the card is missing or malformed; names the file.
    """
    path = persona_path(world, entity)
    if path is None:
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        raise BadPersona(f"{path}: persona card is missing") from None
    problems = persona_problems(text)
    if problems:
        raise BadPersona(f"{path}: {'; '.join(problems)}")
    return parse_persona(text)
