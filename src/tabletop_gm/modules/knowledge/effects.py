"""Knowledge's effect: `reveal` makes a character know something (ADR 0037).

Registered by the module's manifest, not on import (ADR 0038).
"""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.entity import EntityType, freeze
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.resolution import EffectResult
from tabletop_gm.effects.base import Applied, Effect, Refusal, lookup
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.modules.knowledge.model import (
    NAME,
    NEVER,
    Disclosure,
    Fact,
    KnowledgeState,
    StandaloneFact,
    knowledge_of,
    knowledge_state,
    knows_rule,
    next_handle,
    rules_by_ref,
)

REVEALED = "knowledge.revealed"
"""The type of event a reveal records: `ref` and who learned it, `to`."""
HANDLE_ASSIGNED = "knowledge.handle_assigned"
"""The type of event recording a new handle: `to`, `entity`, `handle`."""


class RevealParams(BaseModel):
    """Parameters of `reveal`.

    Attributes:
        ref: The fact or disclosed attribute, e.g. `npc.odo.look`.
        to: The character who learns it.
    """

    model_config = ConfigDict(extra="forbid")

    ref: str
    to: EntityRef


class Reveal(Effect[RevealParams]):
    """Adds a character to a fact's or disclosed attribute's `known_by`.

    Design: revealing is an effect, so entities stay frozen, each reveal
    is an event and replay stays exact (ADR 0037).
    """

    Params = RevealParams
    event = REVEALED

    def validate(
        self, ctx: EffectContext, params: RevealParams
    ) -> Refusal | None:
        """Refuses unknown refs, non-characters and what is known already.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            `unknown_fact`, `never_revealed`, `not_a_character`,
            `already_known`, or None.
        """
        found = rules_by_ref(ctx.state).get(params.ref)
        if found is None:
            return Refusal(
                reason="unknown_fact", message=f"there is no '{params.ref}'"
            )
        owner, rule = found
        if rule.reveal == NEVER:
            # Design: a `never` fact is engine-only truth; no command,
            # not even its owner's `tell`, reveals it (ADR 0037).
            return Refusal(
                reason="never_revealed",
                message=f"'{params.ref}' is never revealed",
            )
        learner = lookup(ctx, params.to)
        if isinstance(learner, Refusal):
            return learner
        if learner.type != EntityType.CHARACTER:
            return Refusal(
                reason="not_a_character",
                message=f"{learner.name} cannot know things",
            )
        if knows_rule(params.to, owner, rule):
            return Refusal(
                reason="already_known",
                message=f"{learner.name} already knows '{params.ref}'",
            )
        return None

    def apply(self, ctx: EffectContext, params: RevealParams) -> Applied:
        """Returns the fact's holder with the learner added to `known_by`.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            The changed entity, or knowledge's changed state for a
            standalone fact.
        """
        owner, rule = rules_by_ref(ctx.state)[params.ref]
        known = rule.model_copy(
            update={"known_by": (*rule.known_by, params.to)}
        )
        result = EffectResult(
            effect=self.name, data={"ref": params.ref, "to": params.to}
        )
        if owner is None:
            state = ctx.state.data_of(NAME, KnowledgeState)
            facts = tuple(
                known if f is rule and isinstance(known, StandaloneFact) else f
                for f in state.facts
            )
            changed_state = state.model_copy(update={"facts": facts})
            return Applied(module_data={NAME: changed_state}, result=result)
        entity = ctx.state.get(owner)
        fields = knowledge_of(entity)
        if isinstance(known, Fact):
            facts = tuple(known if f is rule else f for f in fields.facts)
            changed = fields.model_copy(update={"facts": facts})
        else:
            assert isinstance(known, Disclosure)
            disclose = freeze(
                {
                    a: known if d is rule else d
                    for a, d in fields.disclose.items()
                }
            )
            changed = fields.model_copy(update={"disclose": disclose})
        return Applied(
            changed=(entity.with_module_data(NAME, changed),), result=result
        )


class AssignHandleParams(BaseModel):
    """Parameters of `assign_handle`.

    Attributes:
        to: The character who perceives.
        entity: What it perceives for the first time.
    """

    model_config = ConfigDict(extra="forbid")

    to: EntityRef
    entity: EntityRef


class AssignHandle(Effect[AssignHandleParams]):
    """Gives a character its handle for an entity it first perceives.

    Design: agents never see author ids; each character refers to others
    by a handle that never changes (ADR 0037).
    """

    Params = AssignHandleParams
    event = HANDLE_ASSIGNED

    def validate(
        self, ctx: EffectContext, params: AssignHandleParams
    ) -> Refusal | None:
        """Refuses unknown entities, nounless ones and second handles.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            `no_noun`, `already_handled`, a lookup refusal, or None.
        """
        viewer = lookup(ctx, params.to)
        if isinstance(viewer, Refusal):
            return viewer
        seen = lookup(ctx, params.entity)
        if isinstance(seen, Refusal):
            return seen
        if seen.noun is None:
            return Refusal(
                reason="no_noun", message=f"{seen.name} has no noun"
            )
        held = knowledge_state(ctx.state).handles_of(params.to)
        if params.entity in held:
            return Refusal(
                reason="already_handled",
                message=f"{viewer.name} already calls it "
                f"'{held[params.entity]}'",
            )
        return None

    def apply(self, ctx: EffectContext, params: AssignHandleParams) -> Applied:
        """Adds the handle to knowledge's state.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            Knowledge's changed state.
        """
        handle = next_handle(
            ctx.state, params.to, ctx.state.get(params.entity)
        )
        state = knowledge_state(ctx.state)
        return Applied(
            module_data={
                NAME: state.with_handle(params.to, params.entity, handle)
            },
            result=EffectResult(
                effect=self.name,
                data={
                    "to": params.to,
                    "entity": params.entity,
                    "handle": handle,
                },
            ),
        )
