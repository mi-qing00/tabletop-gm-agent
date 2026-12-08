"""Knowledge's perspective queries: the world from one character.

Design: no prompt text in the engine. These return what a character knows,
named by its handles, and never an author id or an entity's `notes`; the
ids they carry for resolving are excluded from every dump (ADR 0037). The
models live in `ruleset/perspective.py`, and the module registers these
queries there as the perspective provider (ADR 0040).
"""

from tabletop_gm.core.entity import LOCATION, Attribute, Entity, EntityType
from tabletop_gm.core.space.distance import NoPosition
from tabletop_gm.core.state import GameState
from tabletop_gm.effects.base import Refusal
from tabletop_gm.modules.knowledge.model import (
    NAME_FIELD,
    Fact,
    InspectRule,
    KnowledgeRule,
    knowledge_of,
    knowledge_state,
    knows_rule,
    rules_by_ref,
)
from tabletop_gm.modules.knowledge.sight import in_view
from tabletop_gm.ruleset.content import ATTITUDE
from tabletop_gm.ruleset.perspective import (
    ExitView,
    Here,
    Known,
    KnownFact,
    Own,
    Perceived,
    Perception,
    fact_handle,
)
from tabletop_gm.ruleset.translate import Translator


def knows(state: GameState, actor: str, ref: str) -> bool:
    """Returns whether a character knows a fact or disclosed attribute.

    Args:
        state: The game state.
        actor: The character.
        ref: The reference, e.g. `item.sword.price`.

    Returns:
        True if it knows it; False for an unknown reference.
    """
    found = rules_by_ref(state).get(ref)
    return found is not None and knows_rule(actor, *found)


def resolve_handle(state: GameState, actor: str, handle: str) -> str | Refusal:
    """Returns the entity a character's handle names, for the pipeline.

    Args:
        state: The game state.
        actor: The character whose handle it is.
        handle: The handle, e.g. `goblin_2`.

    Returns:
        The entity's id, or an `unknown_handle` refusal.
    """
    held = knowledge_state(state).handles_of(actor)
    for entity_id, given in held.items():
        if given == handle:
            return entity_id
    return Refusal(
        reason="unknown_handle", message=f"nothing is called '{handle}'"
    )


def _value(entity: Entity, attribute: str) -> Attribute:
    if attribute == NAME_FIELD:
        return entity.name
    return entity.attributes[attribute]


def _name(state: GameState, actor: str, entity: Entity) -> str | None:
    # A disclosed name is known once revealed; any other name once the
    # character has perceived the entity (ADR 0037 amendment).
    disclosure = knowledge_of(entity).disclose.get(NAME_FIELD)
    if disclosure is not None:
        known = knows_rule(actor, entity.id, disclosure)
    else:
        known = entity.id in knowledge_state(state).handles_of(actor)
    return entity.name if known else None


def called(state: GameState, actor: str, entity: Entity) -> str | None:
    """Returns how a character refers to an entity or place.

    Design: one way to name things, used for places, exits and what is
    known elsewhere alike, so a place known by name is named the same
    everywhere (ADR 0035 amendment).

    Args:
        state: The game state.
        actor: The character.
        entity: What it refers to.

    Returns:
        Its known name, else the character's handle for it, else its noun.
    """
    held = knowledge_state(state).handles_of(actor)
    return _name(state, actor, entity) or held.get(entity.id) or entity.noun


def _owner_handle(state: GameState, actor: str, entity: Entity) -> str | None:
    """The owner part of a fact handle: None for the actor's own facts."""
    if entity.id == actor:
        return None
    held = knowledge_state(state).handles_of(actor).get(entity.id)
    return held or (entity.noun or str(entity.type)).replace(" ", "_")


def _place_of(state: GameState, entity: Entity) -> str | None:
    """Where an entity is: its location, or its holder's."""
    holder = state.holder_of(entity.id)
    if holder is not None:
        return state.location_of(holder)
    return entity.relations.get(LOCATION)


def perceive(
    state: GameState, actor: str, translator: Translator
) -> Perception:
    """Returns what a character knows of where it is.

    Args:
        state: The game state.
        actor: The character.
        translator: Its ruleset's labels, for distance and health.

    Returns:
        A `here` record for its location, and one entry per entity there
        (carried ones included) it has a handle for, in order of first
        perception; live labels only while visible.
    """
    where = state.location_of(actor)
    if where is None:
        return Perception(here=None)
    seen = frozenset(in_view(state, actor))
    perceived: list[Perceived] = []
    for entity_id, handle in knowledge_state(state).handles_of(actor).items():
        entity = state.get(entity_id)
        if entity_id == where or _place_of(state, entity) != where:
            continue
        perceived.append(
            _perceived(state, actor, entity, handle, translator, seen)
        )
    return Perception(
        here=_here(state, actor, state.get(where)),
        entities=tuple(perceived),
    )


def _known_facts_of(
    state: GameState, actor: str, entity: Entity
) -> tuple[KnownFact, ...]:
    owner = _owner_handle(state, actor, entity)
    return tuple(
        KnownFact(
            text=fact.text,
            handle=fact_handle(owner, fact.id),
            ref=f"{entity.id}.{fact.id}",
        )
        for fact in knowledge_of(entity).facts
        if knows_rule(actor, entity.id, fact)
    )


def _here(state: GameState, actor: str, location: Entity) -> Here:
    exits = tuple(
        ExitView(
            direction=direction,
            to=called(state, actor, state.get(exit_.to)),
            location=exit_.to,
        )
        for direction, exit_ in location.exits.items()
    )
    return Here(
        name=called(state, actor, location),
        facts=_known_facts_of(state, actor, location),
        exits=exits,
        location=location.id,
    )


def _perceived(
    state: GameState,
    actor: str,
    entity: Entity,
    handle: str,
    translator: Translator,
    in_view: frozenset[str],
) -> Perceived:
    fields = knowledge_of(entity)
    visible = entity.id in in_view
    live: dict[str, str | None] = {}
    if visible:
        holder = state.holder_of(entity.id)
        live["distance"] = _distance(
            state, actor, holder or entity.id, translator
        )
        if entity.type == EntityType.CHARACTER:
            live["health"] = translator.health(state, entity.id)
            attitude = entity.attributes.get(ATTITUDE)
            live["attitude"] = None if attitude is None else str(attitude)
    return Perceived(
        handle=handle,
        noun=entity.noun,
        name=_name(state, actor, entity),
        facts=_known_facts_of(state, actor, entity),
        disclosed={
            attribute: _value(entity, attribute)
            for attribute, rule in fields.disclose.items()
            if attribute != NAME_FIELD and knows_rule(actor, entity.id, rule)
        },
        visible=visible,
        entity=entity.id,
        **live,
    )


def _distance(
    state: GameState, actor: str, other: str, translator: Translator
) -> str | None:
    if other == actor:
        return None
    try:
        return translator.distance_label(state, actor, other)
    except NoPosition:
        return None


def known_facts(state: GameState, actor: str) -> list[Known]:
    """Returns what a character has learned about things not present.

    Its own facts are in `self_knowledge`; its location and what is there
    are in `perceive`.

    Args:
        state: The game state.
        actor: The character.

    Returns:
        Facts and disclosed attributes about entities elsewhere, and
        standalone facts, in reference order of the state.
    """
    where = state.location_of(actor)
    present = {
        e.id
        for e in state.entities.values()
        if where is not None
        and (e.id == where or _place_of(state, e) == where)
    }
    return [
        _known(state, actor, ref, owner, rule)
        for ref, (owner, rule) in rules_by_ref(state).items()
        if owner != actor
        and owner not in present
        and knows_rule(actor, owner, rule)
    ]


def _known(
    state: GameState,
    actor: str,
    ref: str,
    owner: str | None,
    rule: KnowledgeRule,
) -> Known:
    if owner is None:
        assert isinstance(rule, Fact)
        return Known(
            about=None,
            text=rule.text,
            handle=fact_handle(None, rule.id),
            ref=ref,
        )
    entity = state.get(owner)
    about = called(state, actor, entity)
    part = ref.removeprefix(f"{owner}.")
    handle = fact_handle(_owner_handle(state, actor, entity), part)
    if isinstance(rule, Fact):
        return Known(about=about, text=rule.text, handle=handle, ref=ref)
    return Known(
        about=about,
        attribute=part,
        value=_value(entity, part),
        handle=handle,
        ref=ref,
    )


def self_knowledge(state: GameState, actor: str) -> list[Own]:
    """Returns a character's own facts and disclosed attributes.

    For the character's own briefing only: it includes `never` facts,
    which no one else ever learns (ADR 0037 amendment).

    Args:
        state: The game state.
        actor: The character.

    Returns:
        Its facts, then its disclosed attributes, in file order.
    """
    entity = state.get(actor)
    fields = knowledge_of(entity)
    own = [
        Own(
            text=fact.text,
            reveal=_rule_name(fact),
            handle=fact_handle(None, fact.id),
            ref=f"{actor}.{fact.id}",
        )
        for fact in fields.facts
    ]
    own += [
        Own(
            attribute=attribute,
            value=_value(entity, attribute),
            reveal=_rule_name(rule),
            handle=fact_handle(None, attribute),
            ref=f"{actor}.{attribute}",
        )
        for attribute, rule in fields.disclose.items()
    ]
    return own


def _rule_name(rule: KnowledgeRule) -> str:
    reveal = rule.reveal
    return "inspect" if isinstance(reveal, InspectRule) else reveal


class KnowledgePerspective:
    """The knowledge module's perspective provider (ADR 0040)."""

    def perceive(
        self, state: GameState, actor: str, translator: Translator
    ) -> Perception:
        """As the module's `perceive`.

        Args:
            state: The game state.
            actor: The character.
            translator: Its ruleset's labels.

        Returns:
            What the character knows of where it is.
        """
        return perceive(state, actor, translator)

    def known_facts(self, state: GameState, actor: str) -> list[Known]:
        """As the module's `known_facts`.

        Args:
            state: The game state.
            actor: The character.

        Returns:
            What it has learned about things not present.
        """
        return known_facts(state, actor)

    def self_knowledge(self, state: GameState, actor: str) -> list[Own]:
        """As the module's `self_knowledge`.

        Args:
            state: The game state.
            actor: The character.

        Returns:
            Its own facts and disclosed attributes.
        """
        return self_knowledge(state, actor)
