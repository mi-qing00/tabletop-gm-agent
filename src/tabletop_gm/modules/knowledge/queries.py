"""The query interface briefings read: the world from one character.

Design: no prompt text in the engine. These return what a character knows,
named by its handles, and never an author id or an entity's `notes`; the
ids they carry for resolving are excluded from every dump (ADR 0037).
"""

from pydantic import BaseModel, ConfigDict, Field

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
from tabletop_gm.ruleset.translate import Translator


class KnownFact(BaseModel):
    """A fact a character knows.

    Attributes:
        text: The fact.
        ref: Its reference, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    text: str
    ref: str = Field(exclude=True)


class Perceived(BaseModel):
    """Something a character knows is in its location.

    Attributes:
        handle: What the character calls it.
        noun: What it is.
        name: Its name, if known; None while a disclosed name is unknown.
        facts: The facts the character knows about it.
        disclosed: Disclosed attributes the character knows, with their
            current values.
        visible: Whether the character sees it now.
        distance: The distance label, only while visible.
        health: The health label, only while visible.
        attitude: The attitude label, only while visible.
        entity: Its id, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    handle: str
    noun: str | None
    name: str | None
    facts: tuple[KnownFact, ...] = ()
    disclosed: dict[str, Attribute] = Field(
        default_factory=dict[str, Attribute]
    )
    visible: bool
    distance: str | None = None
    health: str | None = None
    attitude: str | None = None
    entity: str = Field(exclude=True)


class ExitView(BaseModel):
    """A way out of the character's location.

    Attributes:
        direction: Its direction, e.g. `east`.
        to: What the character knows of where it leads: its name if
            known, else its noun.
        location: The destination's id, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    direction: str
    to: str | None
    location: str = Field(exclude=True)


class Here(BaseModel):
    """The character's current location, as it knows it.

    Attributes:
        name: Its name if known, else its noun.
        facts: The facts the character knows about it.
        exits: Its exits, by direction.
        location: Its id, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    name: str | None
    facts: tuple[KnownFact, ...] = ()
    exits: tuple[ExitView, ...] = ()
    location: str = Field(exclude=True)


class Perception(BaseModel):
    """What a character knows of where it is (ADR 0037 amendment).

    Attributes:
        here: Its location; None if it is in none.
        entities: What it knows is there, in order of first perception.
    """

    model_config = ConfigDict(frozen=True)

    here: Here | None
    entities: tuple[Perceived, ...] = ()


class Own(BaseModel):
    """One of a character's own facts or disclosed attributes.

    For that character's own briefing only: it includes what is never
    revealed (ADR 0037 amendment).

    Attributes:
        text: The fact, for a fact.
        attribute: The attribute, for a disclosed attribute.
        value: Its current value, for a disclosed attribute.
        reveal: How others may learn it: `sight`, `told`, `inspect`,
            `read` or `never`.
        ref: Its reference, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    text: str | None = None
    attribute: str | None = None
    value: Attribute | None = None
    reveal: str
    ref: str = Field(exclude=True)


class Known(BaseModel):
    """A fact or disclosed attribute about something not present.

    Attributes:
        about: The handle of what it is about, else its noun or public
            name; None for a standalone fact.
        text: The fact, for a fact.
        attribute: The attribute, for a disclosed attribute.
        value: Its current value, for a disclosed attribute.
        ref: Its reference, for resolving only; never dumped.
    """

    model_config = ConfigDict(frozen=True)

    about: str | None
    text: str | None = None
    attribute: str | None = None
    value: Attribute | None = None
    ref: str = Field(exclude=True)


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


def _label(state: GameState, actor: str, entity: Entity) -> str | None:
    return _name(state, actor, entity) or entity.noun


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
    return tuple(
        KnownFact(text=fact.text, ref=f"{entity.id}.{fact.id}")
        for fact in knowledge_of(entity).facts
        if knows_rule(actor, entity.id, fact)
    )


def _here(state: GameState, actor: str, location: Entity) -> Here:
    exits = tuple(
        ExitView(
            direction=direction,
            to=_label(state, actor, state.get(exit_.to)),
            location=exit_.to,
        )
        for direction, exit_ in location.exits.items()
    )
    return Here(
        name=_label(state, actor, location),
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
        return Known(about=None, text=rule.text, ref=ref)
    entity = state.get(owner)
    about = _about(state, actor, entity)
    if isinstance(rule, Fact):
        return Known(about=about, text=rule.text, ref=ref)
    attribute = ref.removeprefix(f"{owner}.")
    return Known(
        about=about,
        attribute=attribute,
        value=_value(entity, attribute),
        ref=ref,
    )


def _about(state: GameState, actor: str, entity: Entity) -> str | None:
    held = knowledge_state(state).handles_of(actor)
    if entity.id in held:
        return held[entity.id]
    return _label(state, actor, entity)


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
        Own(text=fact.text, reveal=_rule_name(fact), ref=f"{actor}.{fact.id}")
        for fact in fields.facts
    ]
    own += [
        Own(
            attribute=attribute,
            value=_value(entity, attribute),
            reveal=_rule_name(rule),
            ref=f"{actor}.{attribute}",
        )
        for attribute, rule in fields.disclose.items()
    ]
    return own


def _rule_name(rule: KnowledgeRule) -> str:
    reveal = rule.reveal
    return "inspect" if isinstance(reveal, InspectRule) else reveal
