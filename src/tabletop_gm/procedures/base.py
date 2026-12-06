"""The procedure interface, its registry, and the runner the engine supplies.

Resolution levels start at two; criticals are a flag (ADR 0008).
"""

from collections.abc import Callable, Mapping
from typing import Any, ClassVar

from pydantic import BaseModel, ValidationError

from tabletop_gm.core.registry import Registry
from tabletop_gm.effects.base import Refusal, check_harmful_params
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.resolution import Resolved

NATURAL_1 = 1
"""A d20 showing this is a critical failure, whatever the total."""


class Procedure[P: BaseModel]:
    """A recipe for settling an uncertain command.

    Attributes:
        name: The registered name.
        categories: Labels such as "harmful", read by combat and policy
            checks.
        Params: The model its parameters are validated against.
    """

    name: ClassVar[str]
    categories: ClassVar[frozenset[str]] = frozenset()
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
    name: str, categories: frozenset[str] = frozenset()
) -> Callable[[type[P]], type[P]]:
    """Returns a class decorator that registers a procedure under `name`.

    Args:
        name: The name `Resolve` nodes use.
        categories: Labels such as "harmful".

    Returns:
        The decorator. It raises ValueError if the procedure is harmful and
        its params have no `target` field.
    """

    def register(cls: type[P]) -> type[P]:
        check_harmful_params("procedure", name, categories, cls.Params)
        cls.name = name
        cls.categories = categories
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
