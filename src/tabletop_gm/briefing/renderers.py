"""The briefing blocks (ADR 0035 amendment, ADR 0037).

Every block renders from one actor's perspective, naming things by that
actor's handles. None ever renders an author id or a mechanics number
(hit points, armour, difficulties, modifiers, rolls); story numbers the
actor knows, such as coins or a told price, may appear.
"""

from collections.abc import Iterable
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from tabletop_gm.briefing.blocks import briefing_block
from tabletop_gm.briefing.sources import Happened, Sources
from tabletop_gm.core.entity import WIELDING, Trigger
from tabletop_gm.engine import TurnView
from tabletop_gm.procedures.triggers import REACTION_QUEUED
from tabletop_gm.procedures.turns import COMBAT_START
from tabletop_gm.ruleset.commands import ACTOR
from tabletop_gm.ruleset.perspective import KnownFact, Perceived
from tabletop_gm.ruleset.translate import LabelType
from tabletop_gm.ruleset.yaml_loader import load_yaml

CATALOGUE_FILE = Path("content/agents/catalogue.yaml")
"""How the catalogue describes each parameter."""
YOU = "you"
"""How a briefing names its own actor."""
SOMETHING = "something"
"""How a briefing names what the actor has no word for."""
SECRET = "never"
"""The reveal rule of a fact no one else ever learns."""
NAME = "name"
"""The disclosed attribute that is a name; `self` says it once."""
LIST = "- "
"""Starts a line of a structured list."""


class ParamHints(BaseModel):
    """`catalogue.yaml`: how to fill each parameter.

    Attributes:
        types: By parameter type.
        params: By parameter name, beating its type.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    types: dict[str, str]
    params: dict[str, str]

    def hint(self, name: str, type_: str) -> str:
        """Returns how to fill one parameter.

        Args:
            name: The parameter's name.
            type_: Its type.

        Returns:
            The hint.
        """
        return self.params.get(name) or self.types.get(type_, type_)


@cache
def param_hints(path: Path = CATALOGUE_FILE) -> ParamHints:
    """Loads the parameter hints once.

    Args:
        path: The catalogue file.

    Returns:
        The hints.
    """
    return ParamHints.model_validate(load_yaml(path))


# --- Naming --------------------------------------------------------------


def handle_of(sources: Sources, entity_id: str | None) -> str:
    """Returns what the actor calls an entity; never its author id.

    Args:
        sources: The briefing's sources.
        entity_id: The entity.

    Returns:
        Its handle, the place's name, `you`, its noun or `something`.
    """
    if entity_id is None:
        return SOMETHING
    if entity_id == sources.actor:
        return YOU
    view = sources.view.perception
    for seen in view.entities:
        if seen.entity == entity_id:
            return seen.handle
    if view.here is not None and view.here.location == entity_id:
        return view.here.name or SOMETHING
    for exit_ in view.here.exits if view.here else ():
        if exit_.location == entity_id:
            return exit_.to or SOMETHING
    found = sources.state.entities.get(entity_id)
    return (found.noun if found else None) or SOMETHING


def _words(reason: str) -> str:
    return reason.replace("_", " ")


def _facts(facts: Iterable[KnownFact]) -> list[str]:
    return [f.text for f in facts]


def _seen_line(seen: Perceived) -> str:
    # The handle already says the noun; a known name adds to it.
    labels = [x for x in (seen.distance, seen.health, seen.attitude) if x]
    parts = [seen.handle, *([seen.name] if seen.name else []), *labels]
    parts += [f"{k}: {v}" for k, v in seen.disclosed.items()]
    parts += _facts(seen.facts)
    return " | ".join(parts)


def _seen_prose(seen: Perceived) -> str:
    called = seen.name or f"a {seen.noun or SOMETHING}"
    labels = ", ".join(
        x for x in (seen.distance, seen.health, seen.attitude) if x
    )
    text = f"{called} ({seen.handle})" + (f", {labels}" if labels else "")
    known = [*_facts(seen.facts)]
    known += [f"its {k} is {v}" for k, v in seen.disclosed.items()]
    return text + (": " + "; ".join(known) if known else "") + "."


def _visible(sources: Sources) -> list[Perceived]:
    return [p for p in sources.view.perception.entities if p.visible]


# --- Blocks --------------------------------------------------------------


def _player_words(sources: Sources) -> str:
    return sources.player_words or ""


def _last_narration(sources: Sources) -> str:
    told = [e.narration for e in sources.recent if e.narration]
    return told[-1] if told else ""


def _here(sources: Sources) -> str:
    here = sources.view.perception.here
    if here is None:
        return ""
    lines = [f"place: {here.name or SOMETHING}"]
    lines += [LIST + text for text in _facts(here.facts)]
    lines += [f"exit {e.direction}: {e.to or SOMETHING}" for e in here.exits]
    return "\n".join(lines)


def _here_prose(sources: Sources) -> str:
    here = sources.view.perception.here
    if here is None:
        return ""
    text = f"You are in {here.name or 'an unknown place'}."
    facts = _facts(here.facts)
    if facts:
        text += " " + "; ".join(facts).capitalize() + "."
    if here.exits:
        ways = ", ".join(
            f"{e.direction} to {e.to or 'somewhere'}" for e in here.exits
        )
        text += f" Ways out: {ways}."
    return text


def _in_view(sources: Sources) -> str:
    return "\n".join(LIST + _seen_line(p) for p in _visible(sources))


def _in_view_prose(sources: Sources) -> str:
    return " ".join(_seen_prose(p) for p in _visible(sources))


def _known_elsewhere(sources: Sources) -> str:
    lines: list[str] = []
    for known in sources.view.known:
        about = known.about or "the world"
        said = known.text or f"{known.attribute}: {known.value}"
        lines.append(f"{LIST}{about}: {said}")
    return "\n".join(lines)


def _turn_words(turn: TurnView | None, actor: str) -> list[str]:
    if turn is None:
        return []
    words = [f"mode: {turn.mode}"]
    if turn.actor != actor:
        return words
    words.append("it is your turn")
    if turn.actions_left is not None:
        words.append("action: " + ("ready" if turn.actions_left else "spent"))
    if turn.feet_left is not None:
        words.append("movement: " + ("left" if turn.feet_left else "spent"))
    return words


def _self(sources: Sources) -> str:
    me = sources.state.get(sources.actor)
    lines = [f"you are {me.name}"]
    health = sources.translator.health(sources.state, sources.actor)
    if health:
        lines.append(f"health: {health}")
    wielding = me.relations.get(WIELDING)
    if wielding:
        lines.append(f"wielding: {handle_of(sources, wielding)}")
    held = [handle_of(sources, i) for i in me.inventory if i != wielding]
    if held:
        lines.append("carrying: " + ", ".join(held))
    lines += [
        f"{own.attribute}: {own.value}"
        for own in sources.view.own
        if own.attribute not in (None, NAME)
    ]
    lines += _turn_words(sources.turn, sources.actor)
    return "\n".join(lines)


def _self_knowledge(sources: Sources) -> str:
    lines: list[str] = []
    for own in sources.view.own:
        said = own.text or f"your {own.attribute} is {own.value}"
        secret = " (a secret: never told)" if own.reveal == SECRET else ""
        lines.append(f"{LIST}{said}{secret}")
    return "\n".join(lines)


def _catalogue(sources: Sources) -> str:
    me = sources.state.get(sources.actor)
    names = me.menu if me.menu is not None else sorted(sources.ruleset.commands)
    hints = param_hints()
    lines: list[str] = []
    for name in names:
        loaded = sources.ruleset.commands.get(name)
        if loaded is None:
            continue
        command = loaded.command
        params = [
            f"{p}: {hints.hint(p, t)}"
            for p, t in command.params.items()
            if p != ACTOR
        ]
        filled = f" ({'; '.join(params)})" if params else ""
        lines.append(f"{LIST}{name}: {command.description}{filled}")
    return "\n".join(lines)


def _choice_labels(sources: Sources) -> str:
    lines: list[str] = []
    for name, label_set in sources.ruleset.labels.items():
        if label_set.type != LabelType.CHOICE:
            continue
        options = sources.translator.options(name)
        lines.append(
            f"{name}: "
            + "; ".join(f"{o.name} ({o.description})" for o in options)
        )
    return "\n".join(lines)


def _persona(sources: Sources) -> str:
    return sources.persona or ""


def _reacting_to(sources: Sources) -> str:
    turns = sources.state.turn_order
    reacting = turns.reacting if turns is not None else None
    if reacting is None or reacting.character != sources.actor:
        return ""
    who = handle_of(sources, reacting.source)
    # The cause is the command that queued this reaction; it may have
    # come in an earlier message, and then only the trigger is told.
    cause = next(
        (
            h
            for h in reversed(sources.happened)
            if h.result is not None
            and any(
                e.type == REACTION_QUEUED
                and e.data.get("character") == sources.actor
                for e in h.result.events
            )
        ),
        None,
    )
    if reacting.trigger == Trigger.ADDRESSED:
        text = f"The {who} has spoken to you"
    else:
        text = f"You saw the {who} do harm"
    if cause is not None:
        text += f": they {_deed(sources, cause, past=True)}"
    return text + "."


def _arg(sources: Sources, value: str) -> str:
    """Names an argument: an entity by handle, a ref as its thing's."""
    if value in sources.state.entities:
        return handle_of(sources, value)
    owner, _, part = value.rpartition(".")
    if owner in sources.state.entities:
        return f"{handle_of(sources, owner)}'s {_words(part)}"
    return _words(value)


def _deed(sources: Sources, done: Happened, past: bool = False) -> str:
    args = [_arg(sources, v) for v in done.args.values()]
    what = _words(done.command) + (" " + ", ".join(args) if args else "")
    if done.refusal is None:
        return f"did {what}" if past else what
    return f"tried to {what}, but could not: {_words(done.refusal)}"


def _recent(sources: Sources) -> str:
    lines: list[str] = []
    for entry in sources.recent:
        if entry.text:
            lines.append(f"player: {entry.text}")
        lines += [
            f'{handle_of(sources, line.speaker)}: "{line.words}"'
            for line in entry.lines
        ]
        if entry.narration:
            lines.append(f"narrator: {entry.narration}")
    return "\n".join(lines)


def _results(sources: Sources) -> str:
    lines: list[str] = []
    for done in sources.happened:
        lines.append(
            f"{LIST}{handle_of(sources, done.actor)} {_deed(sources, done)}"
        )
        result = done.result
        for resolution in result.resolutions if result else ():
            labels = [resolution.verdict, resolution.margin, resolution.blow]
            lines.append(
                f"  {resolution.procedure} against "
                f"{handle_of(sources, resolution.target)}: "
                + ", ".join(str(x) for x in labels if x)
            )
            lines += [
                f"  {handle_of(sources, who)}: {c.before} -> {c.after}"
                for who, c in resolution.health.items()
            ]
        if result and any(e.type == COMBAT_START for e in result.events):
            lines.append("  combat started")
    lines += [
        f'{LIST}{line_speaker}: "{line.words}"'
        for line in sources.lines
        for line_speaker in [handle_of(sources, line.speaker)]
    ]
    lines += _learned(sources)
    lines += [
        f"{LIST}not done: {s.command}"
        + (f" {s.target}" if s.target else "")
        + f" ({_words(s.why)})"
        for s in sources.steps_left
    ]
    return "\n".join(lines)


def _learned(sources: Sources) -> list[str]:
    """What the actor learned this message, from its two perspectives."""
    if sources.before_view is None:
        return []
    old = sources.before_view.refs()
    lines: list[str] = []
    for seen in sources.view.perception.entities:
        lines += [
            f"{LIST}learned about {seen.handle}: {f.text}"
            for f in seen.facts
            if f.ref not in old
        ]
        lines += [
            f"{LIST}learned: {seen.handle}'s {k} is {v}"
            for k, v in seen.disclosed.items()
            if f"{seen.entity}.{k}" not in old
        ]
    lines += [
        f"{LIST}learned about {k.about or 'the world'}: "
        + (k.text or f"{k.attribute} is {k.value}")
        for k in sources.view.known
        if k.ref not in old
    ]
    return lines


BLOCKS = (
    briefing_block("player_words", "The player's words", 60, _player_words),
    briefing_block("last_narration", "Last narration", 120, _last_narration),
    briefing_block("here", "Here", 150, _here, _here_prose),
    briefing_block("in_view", "In view", 250, _in_view, _in_view_prose),
    briefing_block("known_elsewhere", "Known elsewhere", 150, _known_elsewhere),
    briefing_block("self", "You", 80, _self),
    briefing_block(
        "self_knowledge", "What you know of yourself", 150, _self_knowledge
    ),
    briefing_block("catalogue", "Commands", 300, _catalogue),
    briefing_block(
        "choice_labels", "Labels you may choose", 250, _choice_labels
    ),
    briefing_block("persona", "Who you are", 300, _persona),
    briefing_block("reacting_to", "Why you act now", 60, _reacting_to),
    briefing_block("recent", "Recently", 300, _recent),
    briefing_block("results", "What happened", 250, _results),
)
"""Every block, registered when this module is imported."""
