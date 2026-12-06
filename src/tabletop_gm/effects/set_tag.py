"""Add a tag defined in the ruleset to an entity."""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.entity import Tag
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


class SetTagParams(BaseModel):
    """Parameters of `set_tag`.

    Attributes:
        entity: Who gets the tag.
        tag: A tag defined in tags.yaml.
        source: The entity that caused it, if any.
        until_round: The last combat round it lasts, if limited; it
            ends when that round ends (ADR 0030).
    """

    model_config = ConfigDict(extra="forbid")

    entity: EntityRef
    tag: str
    source: EntityRef | None = None
    until_round: int | None = None


def unknown_tag(ctx: EffectContext, tag: str) -> Refusal | None:
    """Refuses a tag the ruleset doesn't define.

    Args:
        ctx: The command context.
        tag: The tag's name.

    Returns:
        An `unknown_tag` refusal, or None if the tag is defined.
    """
    if tag in ctx.ruleset.tags:
        return None
    return Refusal(reason="unknown_tag", message=f"there is no tag '{tag}'")


@effect("set_tag")
class SetTag(Effect[SetTagParams]):
    """Adds a tag, replacing one of the same name."""

    Params = SetTagParams

    def validate(
        self, ctx: EffectContext, params: SetTagParams
    ) -> Refusal | None:
        """Refuses unknown entities and tags.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A refusal, or None.
        """
        entity = lookup(ctx, params.entity)
        if isinstance(entity, Refusal):
            return entity
        return unknown_tag(ctx, params.tag)

    def apply(self, ctx: EffectContext, params: SetTagParams) -> Applied:
        """Adds the tag.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            The tagged copy.
        """
        entity = ctx.state.get(params.entity)
        tag = Tag(
            name=params.tag,
            source=params.source,
            until_round=params.until_round,
        )
        others = [t for t in entity.tags if t.name != params.tag]
        return Applied(
            changed=(entity.with_tags(*others, tag),),
            result=EffectResult(
                effect=self.name,
                data={"entity": entity.id, **tag.model_dump(mode="json")},
            ),
        )
