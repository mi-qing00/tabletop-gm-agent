"""Narration styles: data, not code (ADR 0035).

Each style is a set of narrator instruction blocks plus a length budget;
a session chooses one and `meta` switches it.
"""

from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tabletop_gm.ruleset.yaml_loader import load_yaml

STYLES_FILE = Path("content/agents/styles.yaml")
"""The styles file."""


class Style(BaseModel):
    """One narration style.

    Attributes:
        description: What it is like, for the player.
        words: About how many words a narration runs to.
        instructions: Narrator instruction block files, relative to the
            narrator's prompt version folder.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    description: str
    words: int = Field(gt=0)
    instructions: list[str] = Field(default_factory=list[str])


class Styles(BaseModel):
    """The styles file.

    Attributes:
        default: The style a session starts with.
        fallback: The in-fiction line said when an agent fails twice.
        styles: Every style, by name.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    default: str
    fallback: str
    styles: dict[str, Style]

    @model_validator(mode="after")
    def _default_exists(self) -> "Styles":
        if self.default not in self.styles:
            raise ValueError(f"default style '{self.default}' is not defined")
        return self

    @property
    def names(self) -> list[str]:
        """The style names, in file order."""
        return list(self.styles)


@cache
def load_styles(path: Path = STYLES_FILE) -> Styles:
    """Loads the styles once.

    Args:
        path: The styles file.

    Returns:
        The styles.
    """
    return Styles.model_validate(load_yaml(path))
