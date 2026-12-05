"""Prompt block renderers.

Design: a prompt is a template whose slots are filled by blocks; each block is
a small registered function from a state view to text, so it can be tested
alone and switched off per role or per eval run (ADR 0013).
"""

from collections.abc import Callable, Mapping

from tabletop_gm.core.registry import Registry

StateView = Mapping[str, object]
"""The compact, label-only view of the state a role is shown."""

BlockOptions = Mapping[str, object]
"""A block's options from prompt.yaml, e.g. {"max_entries": 5}."""

BlockRenderer = Callable[[StateView, BlockOptions], str]
"""Renders one block's text from the view and the block's options."""

BLOCKS: Registry[BlockRenderer] = Registry("prompt block")


def block(name: str) -> Callable[[BlockRenderer], BlockRenderer]:
    """Returns a decorator that registers a block renderer.

    Example: `@block("precedents")`.

    Args:
        name: The template slot the block fills.

    Returns:
        The decorator.
    """
    return BLOCKS.register(name)
