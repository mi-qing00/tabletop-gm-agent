"""Knowledge's requirement types: `knows` and `within` (ADR 0037).

Registered by the module's manifest, so commands can require that the
actor knows something, or that a listener is close enough to hear.
"""

from typing import Self

from pydantic import BaseModel, ConfigDict, PositiveInt, model_validator

from tabletop_gm.core.requirements import ACTOR, RequirementType, Subject
from tabletop_gm.core.space.distance import NoPosition, distance_between
from tabletop_gm.core.state import DifferentLocations, GameState
from tabletop_gm.modules.knowledge.model import fact_ref
from tabletop_gm.modules.knowledge.queries import knows

KNOWS = "knows"
"""The requirement that the actor knows a fact or disclosed attribute."""
WITHIN = "within"
"""The requirement that an entity is in the actor's location, close by."""


class KnowsSpec(BaseModel):
    """The body of `knows`: `{subject, attribute | fact}` or `{ref}`.

    Attributes:
        subject: The entity the fact or attribute is on.
        attribute: A disclosed attribute of the subject, e.g. `price`.
        fact: One of the subject's facts, by its local id.
        ref: A whole reference instead, e.g. `item.sword.price`, as a
            command's text argument gives it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    subject: Subject | None = None
    attribute: str | None = None
    fact: str | None = None
    ref: str | None = None

    @model_validator(mode="after")
    def _one_form(self) -> Self:
        named = [n for n in (self.attribute, self.fact) if n is not None]
        if self.ref is not None:
            if self.subject is not None or named:
                raise ValueError("`ref` stands alone, without a subject")
            return self
        if self.subject is None or len(named) != 1:
            raise ValueError(
                "`knows` needs a subject and one of attribute or fact, or "
                "a ref"
            )
        return self

    def ref_for(self, actor: str) -> str:
        """Returns the reference this requirement asks about.

        Args:
            actor: Who acts, for a subject of `actor`.

        Returns:
            For example `item.sword.price`.
        """
        if self.ref is not None:
            return self.ref
        assert self.subject is not None  # checked when parsed
        subject = actor if self.subject == ACTOR else self.subject
        local = self.attribute if self.attribute is not None else self.fact
        assert local is not None  # checked when parsed
        return fact_ref(subject, local)


class Knows(RequirementType):
    """Holds when the actor knows a fact or disclosed attribute."""

    Spec = KnowsSpec

    def failure(
        self, spec: BaseModel, state: GameState, actor: str
    ) -> str | None:
        """Says what the actor does not know, if it doesn't.

        Args:
            spec: A `KnowsSpec`.
            state: The game state.
            actor: Who acts.

        Returns:
            A sentence when the actor does not know it; None when it does.
        """
        assert isinstance(spec, KnowsSpec)
        ref = spec.ref_for(actor)
        if knows(state, actor, ref):
            return None
        return f"{actor} does not know '{ref}'"


class WithinSpec(BaseModel):
    """The body of `within`: `{of, feet}`.

    Attributes:
        of: The entity that must be close.
        feet: The farthest it may be, in feet.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    of: Subject
    feet: PositiveInt


class Within(RequirementType):
    """Holds when an entity is in the actor's location, within a distance.

    Design: earshot is a distance written in content, such as `tell`'s
    30 ft (ADR 0037); the engine only measures.
    """

    Spec = WithinSpec

    def failure(
        self, spec: BaseModel, state: GameState, actor: str
    ) -> str | None:
        """Says how far away the entity is, if too far.

        Args:
            spec: A `WithinSpec`.
            state: The game state.
            actor: Who acts.

        Returns:
            A sentence when it is elsewhere or too far; None when close.
        """
        assert isinstance(spec, WithinSpec)
        other = actor if spec.of == ACTOR else spec.of
        try:
            feet = distance_between(state, actor, other)
        except (DifferentLocations, NoPosition):
            return f"{other} is not here"
        if feet > spec.feet:
            return f"{other} is {feet} ft away, beyond {spec.feet} ft"
        return None
