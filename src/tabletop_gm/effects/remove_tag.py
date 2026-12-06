"""Remove a tag from an entity."""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.ids import EntityRef
from tabletop_gm.effects.base import (
    Applied,
    Effect,
    EffectResult,
    Refusal,
    effect,
    lookup,
)
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.set_tag import unknown_tag


class RemoveTagParams(BaseModel):
    """Parameters of `remove_tag`.

    Attributes:
        entity: Who loses the tag.
        tag: The tag's name.
    """

    model_config = ConfigDict(extra="forbid")

    entity: EntityRef
    tag: str


@effect("remove_tag")
class RemoveTag(Effect[RemoveTagParams]):
    """Removes a tag the entity carries."""

    Params = RemoveTagParams

    def validate(
        self, ctx: EffectContext, params: RemoveTagParams
    ) -> Refusal | None:
        """Refuses unknown tags and entities that don't carry the tag.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A refusal, or None.
        """
        entity = lookup(ctx, params.entity)
        if isinstance(entity, Refusal):
            return entity
        refusal = unknown_tag(ctx, params.tag)
        if refusal is not None:
            return refusal
        if not entity.has_tag(params.tag):
            return Refusal(
                reason="not_tagged",
                message=f"{entity.name} is not {params.tag}",
            )
        return None

    def apply(self, ctx: EffectContext, params: RemoveTagParams) -> Applied:
        """Removes the tag.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            The untagged copy.
        """
        entity = ctx.state.get(params.entity)
        kept = [t for t in entity.tags if t.name != params.tag]
        return Applied(
            changed=(entity.with_tags(*kept),),
            result=EffectResult(
                effect=self.name, data={"entity": entity.id, "tag": params.tag}
            ),
        )
