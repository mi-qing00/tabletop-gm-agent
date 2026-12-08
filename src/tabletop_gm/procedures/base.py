"""The procedure interface, its registry, and the runner the engine supplies.

Resolution levels start at two; criticals are a flag (ADR 0008).
"""

from collections.abc import Callable, Iterator, Mapping
from typing import Any, ClassVar

from pydantic import BaseModel, ValidationError

from tabletop_gm.core.registry import Registry
from tabletop_gm.effects.base import Refusal, check_harmful_params
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.resolution import Resolved
from tabletop_gm.effects.tree import Node, Resolve, Sequence

NATURAL_1 = 1
"""A d20 showing this is a critical failure, whatever the total."""


class Procedure[P: BaseModel]:
    """A recipe for settling an uncertain command.

    Attributes:
        name: The registered name.
        categories: Labels such as "harmful", read by combat and policy
            checks.
        delegates: Whether it hands back resolutions instead of one of its
            own, as `inspect` does; its `resolve` node then has no
            branches (ADR 0026 amendment).
        Params: The model its parameters are validated against.
    """

    name: ClassVar[str]
    categories: ClassVar[frozenset[str]] = frozenset()
    delegates: ClassVar[bool] = False
    Params: type[P]

    def resolve(self, ctx: EffectContext, params: P) -> Resolved | Refusal:
        """Settles the command.

        Args:
            ctx: The command context; supplies the dice and the ruleset.
            params: Validated parameters.

        Returns:
            The decision, or why the procedure refuses.

        Raises:
            NotImplementedError: Subclasses must override this.
        """
        raise NotImplementedError


# Any: the registry holds procedures with different parameter models.
PROCEDURES: Registry[Procedure[Any]] = Registry("procedure")


def procedure[P: Procedure[Any]](
    name: str,
    categories: frozenset[str] = frozenset(),
    *,
    delegates: bool = False,
) -> Callable[[type[P]], type[P]]:
    """Returns a class decorator that registers a procedure under `name`.

    Args:
        name: The name `Resolve` nodes use.
        categories: Labels such as "harmful".
        delegates: Whether it hands back resolutions instead of its own.

    Returns:
        The decorator. It raises ValueError if the procedure is harmful and
        its params have no `target` field.
    """

    def register(cls: type[P]) -> type[P]:
        check_harmful_params("procedure", name, categories, cls.Params)
        cls.name = name
        cls.categories = categories
        cls.delegates = delegates
        PROCEDURES.add(name, cls())
        return cls

    return register


class ProcedureTable:
    """Runs registered procedures for the interpreter.

    Design: the engine passes this to the interpreter, which cannot import
    procedures itself (ADR 0007).
    """

    def __init__(
        self, procedures: Registry[Procedure[Any]] = PROCEDURES
    ) -> None:
        """Creates the runner.

        Args:
            procedures: The procedures to run; the shared registry by
                default.
        """
        self._procedures = procedures

    def resolve(
        self,
        name: str,
        params: Mapping[str, Any],
        ctx: EffectContext,
    ) -> Resolved | Refusal:
        """Validates the parameters and runs the procedure.

        Args:
            name: The procedure.
            params: Its parameters.
            ctx: The command context.

        Returns:
            Its decision, or an `unknown_procedure` or `bad_params`
            refusal, or the procedure's own refusal.
        """
        if name not in self._procedures:
            return Refusal(
                reason="unknown_procedure",
                message=f"no procedure named {name!r}",
            )
        handler = self._procedures.get(name)
        try:
            validated: BaseModel = handler.Params.model_validate(dict(params))
        except ValidationError as error:
            return Refusal(
                reason="bad_params", message=str(error.errors()[0]["msg"])
            )
        return handler.resolve(ctx, validated)


def _resolves(tree: Node) -> Iterator[Resolve]:
    """Every `resolve` node in a tree, depth first."""
    match tree:
        case Sequence(steps=steps):
            for step in steps:
                yield from _resolves(step)
        case Resolve():
            yield tree
            for branch in (
                tree.on_success,
                tree.on_failure,
                tree.on_critical_success,
                tree.on_critical_failure,
            ):
                if branch is not None:
                    yield from _resolves(branch)
        case _:
            pass


def branch_problems(
    tree: Node, procedures: Registry[Procedure[Any]] = PROCEDURES
) -> list[str]:
    """Reports `resolve` nodes whose branches do not fit their procedure.

    Design: a procedure that settles the command needs both stakes before
    the roll (ADR 0003); a delegating one hands back its own resolutions,
    so branches on it would never run (ADR 0026 amendment).

    Args:
        tree: A command's effect tree, parsed.
        procedures: The registered procedures.

    Returns:
        One line per bad node; unknown procedures are left to the run.
    """
    found: list[str] = []
    for node in _resolves(tree):
        if node.procedure not in procedures:
            continue
        given = [
            name
            for name, branch in (
                ("on_success", node.on_success),
                ("on_failure", node.on_failure),
                ("on_critical_success", node.on_critical_success),
                ("on_critical_failure", node.on_critical_failure),
            )
            if branch is not None
        ]
        if procedures.get(node.procedure).delegates:
            if given:
                found.append(
                    f"procedure '{node.procedure}' delegates to its own "
                    f"resolutions, so its node takes no branches; remove "
                    f"{', '.join(given)}"
                )
        elif node.on_success is None or node.on_failure is None:
            found.append(
                f"procedure '{node.procedure}' needs both on_success and "
                "on_failure, fixed before the roll"
            )
    return found
