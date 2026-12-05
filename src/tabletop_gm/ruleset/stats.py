"""Stat-sheet arithmetic: ability modifiers, proficiency and skill bonuses.

Design: monsters, NPCs and the player use the same rules, so these work on
any character entity (ADR 0021).
"""

from typing import TYPE_CHECKING

from tabletop_gm.core.entity import Entity

if TYPE_CHECKING:
    # Only for annotations: content imports formula, which imports this.
    from tabletop_gm.ruleset.content import Ruleset

SPEED = "speed"
"""The attribute giving a character's speed in feet (ADR 0029)."""
LEVEL = "level"
"""The attribute holding a character's level."""
DEFAULT_LEVEL = 1
"""The level of a character whose content gives none."""

_AVERAGE_SCORE = 10
_SCORE_PER_POINT = 2


def modifier(score: int) -> int:
    """Returns the D&D modifier of an ability score: (score - 10) // 2.

    Args:
        score: An ability score, e.g. 14.

    Returns:
        The modifier, e.g. +2; rounded down, so 9 gives -1.
    """
    return (score - _AVERAGE_SCORE) // _SCORE_PER_POINT


def ability_mod(entity: Entity, ability: str) -> int:
    """Returns an entity's modifier for one ability.

    Args:
        entity: A character.
        ability: An ability name, e.g. "dex".

    Returns:
        The modifier of its score.

    Raises:
        TypeError: If the entity's score is not a number.
    """
    return modifier(entity.number(ability, _AVERAGE_SCORE))


def proficiency_bonus(entity: Entity, ruleset: "Ruleset") -> int:
    """Returns a character's proficiency bonus from the table by level.

    Args:
        entity: A character; level 1 if it has no level.
        ruleset: The ruleset whose proficiency table to use.

    Returns:
        The bonus for its level.

    Raises:
        ValueError: If the level is outside the table.
    """
    level = entity.number(LEVEL, DEFAULT_LEVEL)
    for band in ruleset.proficiency:
        first, last = band.levels
        if first <= level <= last:
            return band.bonus
    raise ValueError(f"{entity.id} has level {level}, outside the table")


def skill_bonus(entity: Entity, skill: str, ruleset: "Ruleset") -> int:
    """Returns a character's bonus for a skill.

    The skill's ability modifier, plus the proficiency bonus if the
    character is proficient in it.

    Args:
        entity: A character.
        skill: A skill defined in skills.yaml.
        ruleset: The ruleset.

    Returns:
        The bonus.

    Raises:
        KeyError: If the ruleset does not define the skill.
    """
    bonus = ability_mod(entity, ruleset.skills[skill].ability)
    if skill in entity.proficiencies:
        bonus += proficiency_bonus(entity, ruleset)
    return bonus


def speed(entity: Entity, ruleset: "Ruleset") -> int:
    """Returns how many feet a character moves in a turn.

    Args:
        entity: The character.
        ruleset: Supplies the default speed.

    Returns:
        Its `speed` attribute, or the ruleset's `default_speed`.
    """
    return entity.number(SPEED, ruleset.default_speed)
