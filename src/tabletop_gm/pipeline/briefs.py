"""Gathers a briefing's sources from a session (ADR 0035 amendment).

Design: one place builds `Sources`, so every role's briefing reads the
state, the perspective and the transcript the same way.
"""

from collections.abc import Mapping, Sequence

from tabletop_gm.briefing.sources import (
    Happened,
    Perspective,
    Sources,
    StepLeft,
    perspective_of,
)
from tabletop_gm.core.state import GameState
from tabletop_gm.pipeline.session import Session
from tabletop_gm.pipeline.transcript import Line
from tabletop_gm.ruleset.translate import Translator

RECENT = 5
"""Transcript entries the `recent` block shows (ADR 0035)."""


def sources_for(
    session: Session,
    actor: str,
    *,
    state: GameState | None = None,
    player_words: str | None = None,
    persona: Mapping[str, str] | None = None,
    happened: Sequence[Happened] = (),
    before: GameState | None = None,
    lines: Sequence[Line] = (),
    steps_left: Sequence[StepLeft] = (),
) -> Sources:
    """Builds one actor's briefing sources.

    Args:
        session: The session.
        actor: Whom the briefing is for.
        state: The state to brief from; the session's if None.
        player_words: The player's message, for the interpreter.
        persona: The actor's persona card, for roleplay.
        happened: This message's commands, for the narrator.
        before: The state before this message, for what was learned.
        lines: What GM characters said this message.
        steps_left: Steps that did not run, and why.

    Returns:
        The sources.
    """
    at = state if state is not None else session.state
    translator = Translator(session.engine.ruleset)
    before_view: Perspective | None = None
    if before is not None:
        before_view = perspective_of(before, actor, translator)
    return Sources(
        state=at,
        ruleset=session.engine.ruleset,
        translator=translator,
        view=perspective_of(at, actor, translator),
        player_words=player_words,
        recent=session.transcript.view(actor).last(RECENT),
        persona=persona,
        turn=session.engine.whose_turn(at),
        happened=happened,
        before_view=before_view,
        lines=lines,
        steps_left=steps_left,
    )
