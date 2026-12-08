"""Building a role's prompt: instruction blocks, then briefing blocks.

Design (ADR 0035): the system message is the role's versioned instruction
blocks, concatenated, byte-identical for every call of that role and
version so providers can cache it. The user message holds the briefing
blocks the role's YAML lists, in order, then the input, then an optional
one-line reminder of the form. A block over its budget is reported, never
cut, until cut rules are chosen from the size report.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from tabletop_gm.agents.model import Message
from tabletop_gm.briefing.blocks import (
    BRIEFING_BLOCKS,
    STRUCTURED,
    BriefingBlock,
    Rendering,
    tokens,
)
from tabletop_gm.briefing.sources import Sources
from tabletop_gm.core.registry import Registry
from tabletop_gm.ruleset.yaml_loader import load_yaml

PROMPTS_DIR = Path("content/agents/prompts")
"""Instruction blocks live in `<role>/<version>/` under here."""
PROMPT_FILE = "prompt.yaml"
"""A role version's list of instruction and briefing blocks."""
BLOCK_SEPARATOR = "\n\n"
"""Between instruction blocks, and between briefing blocks."""

_LOG = logging.getLogger(__name__)


class BadPrompt(ValueError):
    """A role's prompt files are invalid; the message names the file."""


class BlockToggle(BaseModel):
    """One briefing block in a role's list.

    The key is `enabled`, not `on`: YAML reads a bare `on` as true.

    Attributes:
        block: The block's name.
        enabled: Whether it goes into the user message.
        budget: Tokens, replacing the block's own budget.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    block: str
    enabled: bool = True
    budget: int | None = Field(default=None, gt=0)


class PromptConfig(BaseModel):
    """A role version's `prompt.yaml`, with its instruction texts read in.

    Attributes:
        instructions: Instruction block files, in order, relative to the
            version's folder.
        rendering: `structured` or `prose`, for every briefing block.
        briefing: The briefing blocks, in order, with toggles.
        reminder: An optional one-line reminder of the form, last.
        labels: The choice label sets the role may choose from, for its
            `choice_labels` block (ADR 0035 amendment).
        texts: The instruction blocks' contents, in order; read in by
            `load_prompt`.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    instructions: list[str] = Field(default_factory=list[str])
    rendering: Rendering = STRUCTURED
    briefing: list[BlockToggle]
    reminder: str | None = None
    labels: list[str] = Field(default_factory=list[str])
    texts: list[str] = Field(default_factory=list[str], exclude=True)

    @property
    def system(self) -> str:
        """The system message: every instruction block, in order."""
        return BLOCK_SEPARATOR.join(t.strip() for t in self.texts)


def load_prompt(
    role: str,
    version: str,
    root: Path = PROMPTS_DIR,
    blocks: Registry[BriefingBlock] = BRIEFING_BLOCKS,
    *,
    file: str = PROMPT_FILE,
    extra: Sequence[str] = (),
) -> PromptConfig:
    """Loads a role version's prompt files.

    Args:
        role: The role.
        version: The instruction blocks' version, from `roles.yaml`.
        root: The prompts folder.
        blocks: The registered briefing blocks.
        file: The prompt file in the version folder: `prompt.yaml`, or a
            mode's, such as the narrator's `aside.yaml`.
        extra: Instruction block files added after the file's own, such
            as a narration style's (ADR 0035).

    Returns:
        The config, with its instruction texts.

    Raises:
        BadPrompt: If `prompt.yaml` does not fit, names a block that is
            not registered or an instruction file that is missing; the
            message names the file.
    """
    path = root / role / version / file
    try:
        config = PromptConfig.model_validate(load_yaml(path))
    except (ValidationError, OSError) as error:
        raise BadPrompt(f"{path}: {error}") from None
    unknown = [t.block for t in config.briefing if t.block not in blocks]
    if unknown:
        raise BadPrompt(f"{path}: unknown briefing blocks {unknown}")
    config = config.model_copy(
        update={"instructions": [*config.instructions, *extra]}
    )
    texts: list[str] = []
    for name in config.instructions:
        try:
            texts.append((path.parent / name).read_text(encoding="utf-8"))
        except OSError:
            raise BadPrompt(
                f"{path}: instruction block {name!r} is missing"
            ) from None
    return config.model_copy(update={"texts": texts})


@dataclass(frozen=True)
class BlockSize:
    """How big one rendered block was, against its budget.

    Attributes:
        name: The block.
        tokens: Its size.
        budget: Its budget.
    """

    name: str
    tokens: int
    budget: int

    @property
    def over(self) -> bool:
        """Whether it went over its budget."""
        return self.tokens > self.budget


@dataclass(frozen=True)
class Prompt:
    """A built prompt.

    Attributes:
        system: The system message.
        user: The user message.
        sizes: Each rendered briefing block's size, in order.
    """

    system: str
    user: str
    sizes: tuple[BlockSize, ...]

    @property
    def messages(self) -> list[Message]:
        """The system and user messages, for `call_role`."""
        return [
            Message(role="system", content=self.system),
            Message(role="user", content=self.user),
        ]

    @property
    def over_budget(self) -> list[str]:
        """The blocks over their budget, in order."""
        return [size.name for size in self.sizes if size.over]


def render_briefing(
    config: PromptConfig,
    sources: Sources,
    overrides: Mapping[str, bool] | None = None,
    blocks: Registry[BriefingBlock] = BRIEFING_BLOCKS,
) -> list[tuple[BriefingBlock, str, int]]:
    """Renders a role's briefing blocks that are on and have something.

    Args:
        config: The role version's config.
        sources: What the blocks render from.
        overrides: Block name to on or off, beating the YAML (evals).
        blocks: The registered briefing blocks.

    Returns:
        Each block, its text and its budget, in the YAML's order.
    """
    # The role, not the caller, says which label sets it may choose.
    sources = replace(sources, labels=tuple(config.labels))
    rendered: list[tuple[BriefingBlock, str, int]] = []
    for toggle in config.briefing:
        enabled = (overrides or {}).get(toggle.block, toggle.enabled)
        if not enabled:
            continue
        block = blocks.get(toggle.block)
        budget = toggle.budget or block.budget
        text = block.render(sources, config.rendering, budget)
        if text:
            rendered.append((block, text, budget))
    return rendered


def build_prompt(
    config: PromptConfig,
    sources: Sources,
    task: str | None = None,
    overrides: Mapping[str, bool] | None = None,
    blocks: Registry[BriefingBlock] = BRIEFING_BLOCKS,
) -> Prompt:
    """Builds a role's prompt.

    Args:
        config: The role version's config.
        sources: What the briefing blocks render from.
        task: The input, after the briefing blocks.
        overrides: Block name to on or off, beating the YAML (evals).
        blocks: The registered briefing blocks.

    Returns:
        The prompt, with every block's size; a block over budget is
        logged as a warning and kept whole.
    """
    parts: list[str] = []
    sizes: list[BlockSize] = []
    for block, text, budget in render_briefing(
        config, sources, overrides, blocks
    ):
        parts.append(f"## {block.title}\n{text}")
        size = BlockSize(block.name, tokens(text), budget)
        if size.over:
            _LOG.warning(
                "briefing block %s is %d tokens, over its budget of %d",
                size.name,
                size.tokens,
                size.budget,
            )
        sizes.append(size)
    parts += [p for p in (task, config.reminder) if p]
    return Prompt(
        system=config.system,
        user=BLOCK_SEPARATOR.join(parts),
        sizes=tuple(sizes),
    )
