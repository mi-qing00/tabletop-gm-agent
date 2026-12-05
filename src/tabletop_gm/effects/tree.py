"""Effect trees as typed nodes.

Design: trees are a discriminated union parsed before they run, so a typo
such as "sequnce" fails at parse time naming the node (ADR 0015).
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError


class Leaf(BaseModel):
    """Run one effect.

    Attributes:
        kind: Always "effect".
        effect: The registered effect name.
        params: The effect's parameters, validated when the leaf runs.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["effect"] = "effect"
    effect: str
    # Any: each effect validates its own parameters with its Params model.
    params: dict[str, Any] = Field(default_factory=dict[str, Any])


class Sequence(BaseModel):
    """Run each step in order.

    Attributes:
        kind: Always "sequence".
        steps: The nodes to run.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["sequence"] = "sequence"
    steps: list["Node"]


# TODO(qing): M2 - Resolve node (procedure + outcome branches).
Node = Annotated[Leaf | Sequence, Field(discriminator="kind")]
"""Any node of an effect tree."""

_NODE: TypeAdapter[Node] = TypeAdapter(Node)


class BadTree(ValueError):
    """An effect tree does not match the node schema."""


def parse_tree(data: object) -> Node:
    """Parses plain data (from YAML or a builder) into a typed tree.

    Args:
        data: Nested dicts and lists, each node with a "kind".

    Returns:
        The root node.

    Raises:
        BadTree: If any node is malformed. The message names the node by its
            path from the root, e.g. "steps.1".
    """
    try:
        return _NODE.validate_python(data)
    except ValidationError as error:
        first = error.errors()[0]
        path = ".".join(str(part) for part in first["loc"]) or "root"
        raise BadTree(
            f"bad effect tree node at {path}: {first['msg']}"
        ) from None
