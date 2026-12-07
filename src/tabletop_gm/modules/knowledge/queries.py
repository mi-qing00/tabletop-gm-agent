"""The query interface briefings read: the world from one character.

Design: no prompt text in the engine. These return what a character knows,
named by its handles, and never an author id or an entity's `notes`; the
ids they carry for resolving are excluded from every dump (ADR 0037).
"""

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import LOCATION, Attribute, Entity, EntityType
from tabletop_gm.core.space.distance import NoPosition
from tabletop_gm.core.space.sight import visible_from
from tabletop_gm.core.state import GameState
from tabletop_gm.effects.base import Refusal
from tabletop_gm.modules.knowledge.model import (
    NAME_FIELD,
    Fact,
    KnowledgeRule,
    knowledge_of,
    knowledge_state,
    knows_rule,
    rules_by_ref,
)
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
    disclosure = knowledge_of(entity).disclose.get(NAME_FIELD)
    if disclosure is None or knows_rule(actor, entity.id, disclosure):
        return entity.name
    return None


def perceive(
    state: GameState, actor: str, translator: Translator
) -> list[Perceived]:
    """Returns what a character knows is in its location.

    Args:
        state: The game state.
        actor: The character.
        translator: Its ruleset's labels, for distance and health.

    Returns:
        One entry per entity in its location it has a handle for, in
        order of first perception; live labels only while visible.
    """
    where = state.location_of(actor)
    if where is None:
        return []
    in_view = visible_from(state, actor)
    perceived: list[Perceived] = []
    for entity_id, handle in knowledge_state(state).handles_of(actor).items():
        entity = state.get(entity_id)
        if entity.relations.get(LOCATION) != where:
            continue
        perceived.append(
            _perceived(state, actor, entity, handle, translator, in_view)
        )
    return perceived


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
        live["distance"] = _distance(state, actor, entity.id, translator)
        if entity.type == EntityType.CHARACTER:
            live["health"] = translator.health(state, entity.id)
            attitude = entity.attributes.get(ATTITUDE)
            live["attitude"] = None if attitude is None else str(attitude)
    return Perceived(
        handle=handle,
        noun=entity.noun,
        name=_name(state, actor, entity),
        facts=tuple(
            KnownFact(text=fact.text, ref=f"{entity.id}.{fact.id}")
            for fact in fields.facts
            if knows_rule(actor, entity.id, fact)
        ),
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
    try:
        return translator.distance_label(state, actor, other)
    except NoPosition:
        return None


def known_facts(state: GameState, actor: str) -> list[Known]:
    """Returns what a character has learned about things not present.

    Its own facts are not learned, so they are not here; what is in its
    location is in `perceive`.

    Args:
        state: The game state.
        actor: The character.

    Returns:
        Facts and disclosed attributes about entities not in its location,
        and standalone facts, in reference order of the state.
    """
    where = state.location_of(actor)
    present = {
        e.id
        for e in state.entities.values()
        if where is not None and e.relations.get(LOCATION) == where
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
    return entity.noun or _name(state, actor, entity)
