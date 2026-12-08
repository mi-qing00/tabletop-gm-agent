"""Briefing blocks: named renderers from a briefing's sources to text.

Design: each block is a small registered renderer with a token budget and
two renderings, structured for mechanical roles and prose for creative
ones; a role's YAML lists its blocks in order and can switch any off, so
"does this block help?" is a toggle, not a prompt rewrite (ADR 0013,
ADR 0035 and its amendment).
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

from tabletop_gm.briefing.sources import Sources
from tabletop_gm.core.registry import Registry

CHARS_PER_TOKEN = 4
"""Tokens are counted as characters divided by this (ADR 0035)."""

Rendering = Literal["structured", "prose"]
"""Structured sections for mechanical roles; prose for creative ones."""
STRUCTURED: Rendering = "structured"
PROSE: Rendering = "prose"

Render = Callable[[Sources], str]
"""Renders a block from the sources; empty text leaves the block out."""


def tokens(text: str) -> int:
    """Counts tokens the way budgets do.

    Args:
        text: The text.

    Returns:
        Characters divided by `CHARS_PER_TOKEN`, rounded up.
    """
    return math.ceil(len(text) / CHARS_PER_TOKEN)


@dataclass(frozen=True)
class BriefingBlock:
    """One block's renderers and budget.

    Attributes:
        name: The block's name, as role YAML lists it.
        title: Its heading in the user message.
        budget: Tokens it should stay within; over budget only warns.
        structured: The structured rendering.
        prose: The prose rendering.
    """

    name: str
    title: str
    budget: int
    structured: Render
    prose: Render

    def render(
        self,
        sources: Sources,
        rendering: Rendering,
        budget: int | None = None,
    ) -> str:
        """Renders the block.

        Args:
            sources: What it is rendered from.
            rendering: `structured` or `prose`.
            budget: Its budget for this role; its own if None. A block
                may collapse what it says to fit (ADR 0035 amendment).

        Returns:
            The text; empty when there is nothing to say.
        """
        chosen = self.structured if rendering == STRUCTURED else self.prose
        fitted = replace(sources, budget=budget or self.budget)
        return chosen(fitted).strip()


BRIEFING_BLOCKS: Registry[BriefingBlock] = Registry("briefing block")
"""Every briefing block, by name."""


def briefing_block(
    name: str,
    title: str,
    budget: int,
    structured: Render,
    prose: Render | None = None,
) -> BriefingBlock:
    """Registers a briefing block.

    Args:
        name: The block's name.
        title: Its heading.
        budget: Its token budget.
        structured: The structured rendering.
        prose: The prose rendering; the structured one if None.

    Returns:
        The registered block.
    """
    block = BriefingBlock(name, title, budget, structured, prose or structured)
    BRIEFING_BLOCKS.add(name, block)
    return block
