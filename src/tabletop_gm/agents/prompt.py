"""Building a role's prompt from a template and toggled blocks.

Design: what a prompt contains is data in the role's prompt.yaml, so "does
this block help?" is an eval toggle, not a prompt rewrite (ADR 0013).
"""

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.agents.blocks import BLOCKS, BlockRenderer, StateView
from tabletop_gm.core.registry import Registry
from tabletop_gm.ruleset.yaml_loader import load_yaml

_SLOT = re.compile(r"\{\{(\w+)\}\}")


class PromptError(ValueError):
    """A prompt can't be built: a slot has no block, or it is too long."""


class BlockToggle(BaseModel):
    """Whether a block is on, and its options.

    The key is `enabled`, not `on`: YAML reads a bare `on` as true.

    Attributes:
        enabled: Whether the block's text goes into the prompt.
        options: Passed to the block's renderer.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = True
    options: dict[str, object] = Field(default_factory=dict[str, object])


class PromptConfig(BaseModel):
    """A role's prompt.yaml, with its template read in.

    Attributes:
        template: The template text, with `{{block_name}}` slots.
        blocks: Every slot's toggle, by block name.
        budget_chars: The longest the finished prompt may be.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    template: str
    blocks: dict[str, BlockToggle] = Field(
        default_factory=dict[str, BlockToggle]
    )
    budget_chars: int = Field(gt=0)

    @classmethod
    def from_file(cls, path: Path) -> Self:
        """Loads a prompt.yaml and the template file it names.

        Args:
            path: The prompt.yaml. Its `template` is a file name relative to
                the same folder.

        Returns:
            The config, with the template's text in `template`.
        """
        data = load_yaml(path)
        template_path = path.parent / data["template"]
        data["template"] = template_path.read_text(encoding="utf-8")
        return cls.model_validate(data)


@dataclass(frozen=True)
class Prompt:
    """A finished prompt.

    Attributes:
        text: The prompt text.
        blocks_on: Blocks whose text went in, in template order.
        sha256: Hash of `text`, logged to trace behaviour to prompt changes.
    """

    text: str
    blocks_on: tuple[str, ...]
    sha256: str

    @property
    def size(self) -> int:
        """The prompt's length in characters."""
        return len(self.text)


def build_prompt(
    config: PromptConfig,
    view: StateView,
    overrides: Mapping[str, BlockToggle] | None = None,
    blocks: Registry[BlockRenderer] = BLOCKS,
) -> Prompt:
    """Fills a template's slots with the text of the blocks that are on.

    Args:
        config: The role's prompt config.
        view: The state view the blocks render from.
        overrides: Toggles that replace the config's for those blocks, e.g.
            from an eval run.
        blocks: The renderers; the shared registry by default.

    Returns:
        The finished prompt. A switched-off block's slot is left empty.

    Raises:
        PromptError: If a slot has no toggle, or the prompt is over budget.
        KeyError: If a block that is on has no registered renderer.
    """
    toggles = {**config.blocks, **(overrides or {})}
    blocks_on: list[str] = []

    def fill(slot: re.Match[str]) -> str:
        name = slot.group(1)
        if name not in toggles:
            raise PromptError(f"slot {{{{{name}}}}} has no block toggle")
        toggle = toggles[name]
        if not toggle.enabled:
            return ""
        blocks_on.append(name)
        return blocks.get(name)(view, toggle.options)

    text = _SLOT.sub(fill, config.template)
    if len(text) > config.budget_chars:
        raise PromptError(
            f"prompt is {len(text)} characters, over the budget of "
            f"{config.budget_chars} (blocks on: {blocks_on})"
        )
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return Prompt(text=text, blocks_on=tuple(blocks_on), sha256=digest)
