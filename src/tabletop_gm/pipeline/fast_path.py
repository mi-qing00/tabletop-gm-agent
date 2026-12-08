"""The fast path: obvious commands without a model call (ADR 0034).

"go east", "/attack goblin" and "buy the sword" are read by a
deterministic parser against the player's briefing: a verb from a
command's name or synonyms, then at most one target matched against the
player's handles, nouns, known names and exits. It matches only when
exactly one reading fits; anything else, and speech in quotes, goes to
the interpreter. No run is opened for the parser (ADR 0040, hook 3).
"""

import re
from collections.abc import Iterator

from tabletop_gm.agents.interpreter import ACTION, Interpreted, ResolvedStep
from tabletop_gm.briefing.renderers import offered_commands
from tabletop_gm.briefing.sources import Sources
from tabletop_gm.core.entity import EntityType
from tabletop_gm.ruleset.commands import ACTOR, CommandFile
from tabletop_gm.ruleset.perspective import Perceived

SLASH = "/"
"""An optional mark that the line is a command."""
QUOTES = ('"', "“", "”")
"""Speech is never a fast-path command."""
FILLERS = frozenset(
    {"the", "a", "an", "to", "toward", "towards", "at", "with", "from"}
)
"""Words dropped before a target."""
DIRECTION = "direction"
"""The parameter matched against the exits' directions."""
TEXT = "text"
LOCATION = "location"
ANY_ENTITY = "entity"
_WORD = re.compile(r"[a-z0-9_']+")


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _verbs(command: CommandFile) -> list[list[str]]:
    phrases = [command.name.replace("_", " "), *command.synonyms]
    return [_words(p) for p in phrases]


def _names(seen: Perceived) -> set[str]:
    """What a player may type for something: handle, noun or name."""
    names = {seen.handle.lower()}
    for said in (seen.noun, seen.name):
        if said:
            words = [w for w in _words(said) if w not in FILLERS]
            names.add(" ".join(words))
    return names


def _targets(
    sources: Sources, param: str, param_type: str, words: list[str]
) -> Iterator[str]:
    """Every entity id, direction or place the words may name."""
    said = " ".join(w for w in words if w not in FILLERS)
    if not said:
        return
    here = sources.view.perception.here
    if param == DIRECTION:
        for exit_ in here.exits if here else ():
            if said == exit_.direction:
                yield exit_.direction
        return
    if param_type == LOCATION:
        for name, location in sources.view.places().items():
            if said == " ".join(_words(name)):
                yield location
        return
    if param_type == TEXT:
        return
    for seen in sources.view.perception.entities:
        if said not in _names(seen):
            continue
        fits = param_type == ANY_ENTITY or (
            sources.state.get(seen.entity).type == EntityType(param_type)
        )
        if fits:
            yield seen.entity


def _readings(
    sources: Sources, command: CommandFile, words: list[str]
) -> Iterator[ResolvedStep]:
    params = [p for p in command.params if p != ACTOR]
    for verb in _verbs(command):
        if words[: len(verb)] != verb:
            continue
        rest = words[len(verb) :]
        if not params:
            if not rest:
                yield ResolvedStep(command=command.name)
            continue
        if len(params) != 1:
            continue
        [param] = params
        for target in set(
            _targets(sources, param, command.params[param], rest)
        ):
            said = " ".join(w for w in rest if w not in FILLERS)
            yield ResolvedStep(
                command=command.name,
                args={param: target},
                handles={param: said},
            )


def fast_path(sources: Sources, text: str) -> Interpreted | None:
    """Reads an obvious command, or declines.

    Args:
        sources: The player's briefing sources: what it perceives and
            the commands it may use now.
        text: What the player typed.

    Returns:
        An action with one resolved step, if exactly one reading fits;
        None otherwise, for the interpreter.
    """
    if any(q in text for q in QUOTES):
        return None
    words = _words(text.strip().removeprefix(SLASH))
    if not words:
        return None
    readings = {
        (step.command, tuple(sorted(step.args.items()))): step
        for command in offered_commands(sources)
        for step in _readings(sources, command, words)
    }
    if len(readings) != 1:
        return None
    [step] = readings.values()
    return Interpreted(route=ACTION, steps=(step,))
