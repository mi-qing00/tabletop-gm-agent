"""Effect trees as typed nodes.

Design: trees are a discriminated union parsed before they run, so a typo
such as "sequnce" fails at parse time naming the node (ADR 0015).
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError


class Leaf(BaseModel):
    """Run one effect.

    Attributes:
        type: Always "effect".
        effect: The registered effect name.
        params: The effect's parameters, validated when the leaf runs.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Design: `type` shadows a builtin on purpose (ADR 0030).
    type: Literal["effect"] = "effect"
    effect: str
    # Any: each effect validates its own parameters with its Params model.
    params: dict[str, Any] = Field(default_factory=dict[str, Any])


class Sequence(BaseModel):
    """Run each step in order.

    Attributes:
        type: Always "sequence".
        steps: The nodes to run.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Design: `type` shadows a builtin on purpose (ADR 0030).
    type: Literal["sequence"] = "sequence"
    steps: list["Node"]


class Resolve(BaseModel):
    """Settle an uncertain command with a procedure, then branch on it.

    Design: the stakes (both branches) are fixed before the dice roll
    (ADR 0003), so a procedure that settles the command itself needs both
    `on_success` and `on_failure`; a delegating one, which hands back
    resolutions of its own, takes neither (ADR 0026 amendment). Which is
    which is a procedure's, so lint and the engine check it
    (`procedures.base.branch_problems`). A missing critical branch falls
    back to the normal one.

    Attributes:
        type: Always "resolve".
        procedure: The registered procedure, e.g. "check".
        params: The procedure's parameters, validated when it runs.
        on_success: Runs on a success; None only for a delegating
            procedure.
        on_failure: Runs on a failure; None only for a delegating
            procedure.
        on_critical_success: Runs on a critical success, if given.
        on_critical_failure: Runs on a critical failure, if given.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Design: `type` shadows a builtin on purpose (ADR 0030).
    type: Literal["resolve"] = "resolve"
    procedure: str
    # Any: each procedure validates its own parameters with its Params model.
    params: dict[str, Any] = Field(default_factory=dict[str, Any])
    on_success: "Node | None" = None
    on_failure: "Node | None" = None
    on_critical_success: "Node | None" = None
    on_critical_failure: "Node | None" = None


Node = Annotated[Leaf | Sequence | Resolve, Field(discriminator="type")]
"""Any node of an effect tree."""

NOTHING = Sequence(steps=[])
"""A node that does nothing, e.g. a branch with no consequence."""

for _model in (Sequence, Resolve):
    _model.model_rebuild()

_NODE: TypeAdapter[Node] = TypeAdapter(Node)


class BadTree(ValueError):
    """An effect tree does not match the node schema."""


def parse_tree(data: object) -> Node:
    """Parses plain data (from YAML or a builder) into a typed tree.

    Args:
        data: Nested dicts and lists, each node with a "type".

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
