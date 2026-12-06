"""`automatic`: the command simply succeeds; nothing is rolled."""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.resolution import Resolution, Verdict
from tabletop_gm.effects.base import Refusal, lookup
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.resolution import Resolved
from tabletop_gm.procedures.base import Procedure, procedure


class AutomaticParams(BaseModel):
    """Parameters of `automatic`.

    Attributes:
        actor: Who acts.
        target: Who it is directed at, if anyone.
    """

    model_config = ConfigDict(extra="forbid")

    actor: EntityRef
    target: EntityRef | None = None


@procedure("automatic")
class Automatic(Procedure[AutomaticParams]):
    """Always succeeds, with no roll."""

    Params = AutomaticParams

    def resolve(
        self, ctx: EffectContext, params: AutomaticParams
    ) -> Resolved | Refusal:
        """Succeeds.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A success with no rolls, or an `unknown_target` refusal.
        """
        for entity_id in (params.actor, params.target):
            if entity_id is not None:
                found = lookup(ctx, entity_id)
                if isinstance(found, Refusal):
                    return found
        return Resolved(
            resolution=Resolution(
                procedure=self.name,
                actor=params.actor,
                target=params.target,
                verdict=Verdict.SUCCESS,
            )
        )
