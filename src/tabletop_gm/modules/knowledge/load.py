"""Loads a world's standalone facts (ADR 0037)."""

from pathlib import Path

from pydantic import TypeAdapter

from tabletop_gm.modules.knowledge.model import KnowledgeState, StandaloneFact
from tabletop_gm.ruleset.content import ContentError, validate_file

FACTS_FOLDER = "facts"
"""Where a world keeps its standalone facts: one list per file."""

FACTS_FILE: TypeAdapter[list[StandaloneFact]] = TypeAdapter(
    list[StandaloneFact]
)


def load_state(world: Path) -> KnowledgeState:
    """Reads the standalone facts in a world's facts/ folder.

    Args:
        world: The world folder.

    Returns:
        Knowledge's starting state; empty if the folder is missing.

    Raises:
        ContentError: If a file does not match, or repeats a fact id;
            names the file.
    """
    facts: list[StandaloneFact] = []
    seen: dict[str, Path] = {}
    for path in sorted((world / FACTS_FOLDER).glob("*.yaml")):
        for fact in validate_file(FACTS_FILE, path):
            if fact.id in seen:
                raise ContentError(
                    f"{path}: fact '{fact.id}' is already defined in "
                    f"{seen[fact.id]}"
                )
            seen[fact.id] = path
            facts.append(fact.model_copy(update={"source": path}))
    return KnowledgeState(facts=tuple(facts))
