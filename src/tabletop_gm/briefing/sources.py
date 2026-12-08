"""What a briefing is rendered from: one actor's perspective of a state.

Design: the three perspective queries are asked once per briefing, through
the registered provider or the plain-sight fallback, and every block reads
the result (ADR 0035 amendment, ADR 0040).
"""

from dataclasses import dataclass

from tabletop_gm.core.state import GameState
from tabletop_gm.ruleset.perspective import (
    Known,
    Own,
    Perception,
    perspective,
)
from tabletop_gm.ruleset.translate import Translator


@dataclass(frozen=True)
class Perspective:
    """One actor's view of the world at one moment.

    Attributes:
        actor: The character, an entity id; never rendered.
        perception: What it knows of where it is.
        known: What it has learned about things not present.
        own: Its own facts and disclosed attributes, secrets included.
    """

    actor: str
    perception: Perception
    known: list[Known]
    own: list[Own]


def perspective_of(
    state: GameState, actor: str, translator: Translator
) -> Perspective:
    """Asks the perspective provider about one actor.

    Args:
        state: The state.
        actor: The character.
        translator: Its ruleset's labels.

    Returns:
        The actor's perspective.
    """
    provider = perspective()
    return Perspective(
        actor=actor,
        perception=provider.perceive(state, actor, translator),
        known=provider.known_facts(state, actor),
        own=provider.self_knowledge(state, actor),
    )
