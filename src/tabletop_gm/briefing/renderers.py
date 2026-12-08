"""The briefing blocks (ADR 0035 amendment, ADR 0037).

Every block renders from one actor's perspective, naming things by that
actor's handles. None ever renders an author id or a mechanics number
(hit points, armour, difficulties, modifiers, rolls); story numbers the
actor knows, such as coins or a told price, may appear.
"""

from collections.abc import Callable, Iterable, Sequence
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from tabletop_gm.briefing.blocks import briefing_block, tokens
from tabletop_gm.briefing.sources import Happened, Sources
from tabletop_gm.core.entity import WIELDING, Controller, EntityType, Trigger
from tabletop_gm.core.turns import Cause
from tabletop_gm.engine import TurnView
from tabletop_gm.procedures.turns import COMBAT_START
from tabletop_gm.ruleset.commands import (
    ACTOR,
    GM_USE,
    PLAYER_USE,
    CommandFile,
)
from tabletop_gm.ruleset.perspective import (
    KnownFact,
    Perceived,
    fact_handle,
)
from tabletop_gm.ruleset.translate import DISTANCE
from tabletop_gm.ruleset.yaml_loader import load_yaml

CATALOGUE_FILE = Path("content/agents/catalogue.yaml")
"""How the catalogue describes each parameter."""
YOU = "you"
"""How a briefing names its own actor."""
SOMETHING = "something"
"""How a briefing names what the actor has no word for."""
SECRET = "never"
"""The reveal rule of a fact no one else ever learns."""
SIGHT = "sight"
"""The reveal rule of a fact anyone who sees its owner learns."""
NAME = "name"
"""The disclosed attribute that is a name; `self` says it once."""
UNPLACED = 1 << 30
"""Sorts after every distance band."""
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


def _who(sources: Sources, entity_id: str) -> str:
    """Names a character in a sentence: its known name, else `the <handle>`."""
    for seen in sources.view.perception.entities:
        if seen.entity == entity_id and seen.name:
            return seen.name
    return f"the {handle_of(sources, entity_id)}"


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def _words(reason: str) -> str:
    return reason.replace("_", " ")


def _tagged(text: str, handle: str) -> str:
    """A fact as shown, with the handle an agent names it by."""
    return f"{text} [{handle}]"


def _facts(facts: Iterable[KnownFact]) -> list[str]:
    return [_tagged(f.text, f.handle) for f in facts]


def _disclosed(seen: Perceived, prose: bool) -> list[str]:
    return [
        _tagged(
            f"its {k} is {v}" if prose else f"{k}: {v}",
            fact_handle(seen.handle, k),
        )
        for k, v in seen.disclosed.items()
    ]


def _seen_line(seen: Perceived) -> str:
    # The handle already says the noun; a known name adds to it.
    labels = [x for x in (seen.distance, seen.health, seen.attitude) if x]
    parts = [seen.handle, *([seen.name] if seen.name else []), *labels]
    parts += _disclosed(seen, prose=False)
    parts += _facts(seen.facts)
    return " | ".join(parts)


def _seen_prose(seen: Perceived) -> str:
    called = seen.name or f"a {seen.noun or SOMETHING}"
    labels = ", ".join(
        x for x in (seen.distance, seen.health, seen.attitude) if x
    )
    text = f"{called} ({seen.handle})" + (f", {labels}" if labels else "")
    known = [*_facts(seen.facts), *_disclosed(seen, prose=True)]
    return text + (": " + "; ".join(known) if known else "") + "."


# --- In view: order, grouping and collapsing (ADR 0035 amendment) --------


def _is_character(sources: Sources, seen: Perceived) -> bool:
    return sources.state.get(seen.entity).type == EntityType.CHARACTER


def _knows_nothing(seen: Perceived) -> bool:
    return not seen.facts and not seen.disclosed


def _nearness(sources: Sources, label: str | None) -> int:
    """Orders distance labels nearest first, by the band's lower bound."""
    bands = sources.ruleset.labels.get(DISTANCE)
    band = bands.labels.get(label) if bands and label else None
    if band is None:
        return UNPLACED
    return band.min or 0


def _visible(sources: Sources) -> list[Perceived]:
    """What the actor sees, but not what it carries, which `self` lists."""
    seen = [
        p
        for p in sources.view.perception.entities
        if p.visible and sources.state.holder_of(p.entity) != sources.actor
    ]
    # Characters first, then items and features, nearest first.
    return sorted(
        seen,
        key=lambda p: (
            not _is_character(sources, p),
            _nearness(sources, p.distance),
        ),
    )


Row = tuple[Perceived, ...]
"""One line of `in_view`: one entity, or several alike."""


def _rows(sources: Sources) -> list[Row]:
    """Groups things with the same noun of which nothing is known.

    Characters are never grouped; each keeps its own line.
    """
    rows: list[list[Perceived]] = []
    groups: dict[tuple[str | None, ...], list[Perceived]] = {}
    for seen in _visible(sources):
        if _is_character(sources, seen) or not _knows_nothing(seen):
            rows.append([seen])
            continue
        key = (seen.noun, seen.name, seen.distance)
        if key not in groups:
            groups[key] = []
            rows.append(groups[key])
        groups[key].append(seen)
    return [tuple(row) for row in rows]


def _row_line(row: Row) -> str:
    if len(row) == 1:
        return _seen_line(row[0])
    first = row[0]
    handles = ", ".join(p.handle for p in row)
    parts = [handles, *([first.name] if first.name else [])]
    return " | ".join([*parts, *([first.distance] if first.distance else [])])


def _row_prose(row: Row) -> str:
    if len(row) == 1:
        return _seen_prose(row[0])
    first = row[0]
    called = first.name or f"a {first.noun or SOMETHING}"
    handles = ", ".join(p.handle for p in row)
    near = f", {first.distance}" if first.distance else ""
    return f"{called} ({handles}){near}."


def _collapsible(sources: Sources, row: Row, band: str) -> bool:
    return all(
        not _is_character(sources, p)
        and _knows_nothing(p)
        and p.distance == band
        for p in row
    )


def _fit_in_view(
    sources: Sources,
    line: Callable[[Row], str],
    also: Callable[[str, Sequence[str]], str],
    joiner: str,
) -> str:
    """Renders `in_view`, collapsing far unknown items to fit the budget.

    Design: collapse before cutting; every handle stays, and characters
    are never collapsed (ADR 0035 amendment).
    """
    rows = _rows(sources)
    collapsed: list[str] = []

    def text() -> str:
        return joiner.join([*(line(r) for r in rows), *collapsed])

    bands = sources.ruleset.labels.get(DISTANCE)
    farthest_first = sorted(
        bands.labels if bands else (),
        key=lambda b: -_nearness(sources, b),
    )
    for band in farthest_first:
        if sources.budget is None or tokens(text()) <= sources.budget:
            break
        gone = [r for r in rows if _collapsible(sources, r, band)]
        if gone:
            rows = [r for r in rows if r not in gone]
            collapsed.append(also(band, [p.handle for r in gone for p in r]))
    return text()


def _also_line(band: str, handles: Sequence[str]) -> str:
    return f"{LIST}also {band}: {', '.join(handles)}"


def _also_prose(band: str, handles: Sequence[str]) -> str:
    return f"Also {band}: {', '.join(handles)}."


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
        text += " " + _sentence("; ".join(facts)) + "."
    if here.exits:
        ways = ", ".join(
            f"{e.direction} to {e.to or 'somewhere'}" for e in here.exits
        )
        text += f" Ways out: {ways}."
    return text


def _in_view(sources: Sources) -> str:
    return _fit_in_view(
        sources, lambda r: LIST + _row_line(r), _also_line, "\n"
    )


def _in_view_prose(sources: Sources) -> str:
    return _fit_in_view(sources, _row_prose, _also_prose, " ")


def _known_elsewhere(sources: Sources) -> str:
    lines: list[str] = []
    for known in sources.view.known:
        about = known.about or "the world"
        said = known.text or f"{known.attribute}: {known.value}"
        lines.append(f"{LIST}{about}: {_tagged(said, known.handle)}")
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


def _carried(sources: Sources, item: str) -> str:
    """A carried item, with what the actor knows of its numbers."""
    handle = handle_of(sources, item)
    for seen in sources.view.perception.entities:
        if seen.entity == item and seen.disclosed:
            known = "; ".join(_disclosed(seen, prose=False))
            return f"{handle} ({known})"
    return handle


def _self(sources: Sources) -> str:
    me = sources.state.get(sources.actor)
    lines = [f"you are {me.name}"]
    health = sources.translator.health(sources.state, sources.actor)
    if health:
        lines.append(f"health: {health}")
    wielding = me.relations.get(WIELDING)
    if wielding:
        lines.append(f"wielding: {_carried(sources, wielding)}")
    held = [_carried(sources, i) for i in me.inventory if i != wielding]
    if held:
        lines.append("carrying: " + ", ".join(held))
    lines += [
        _tagged(f"{own.attribute}: {own.value}", own.handle)
        for own in sources.view.own
        if own.attribute not in (None, NAME)
    ]
    lines += _turn_words(sources.turn, sources.actor)
    return "\n".join(lines)


def _self_knowledge(sources: Sources) -> str:
    seen: list[str] = []
    known: list[str] = []
    secrets: list[str] = []
    for own in sources.view.own:
        said = own.text or f"your {own.attribute} is {own.value}"
        line = LIST + _tagged(said, own.handle)
        if own.reveal == SIGHT:
            seen.append(line)
        elif own.reveal == SECRET:
            secrets.append(line)
        else:
            known.append(line)
    parts = [
        "\n".join([heading, *lines])
        for heading, lines in (
            ("How others see you:", seen),
            ("What you know:", known),
            ("Your secrets, never told:", secrets),
        )
        if lines
    ]
    return "\n\n".join(parts)


def offered_commands(sources: Sources) -> list[CommandFile]:
    """The commands the actor may use now: its menu, for it, in this mode.

    The catalogue lists exactly these, and a role's reply is checked
    against them (ADR 0035 amendment).

    Args:
        sources: The briefing's sources.

    Returns:
        The commands, in menu order, or by name with no menu.
    """
    me = sources.state.get(sources.actor)
    user = PLAYER_USE if me.controller == Controller.PLAYER else GM_USE
    turns = sources.state.turn_order
    mode = turns.mode if turns is not None else None
    names = me.menu if me.menu is not None else sorted(sources.ruleset.commands)
    found: list[CommandFile] = []
    for name in names:
        loaded = sources.ruleset.commands.get(name)
        if loaded is not None and loaded.command.offered(user, mode):
            found.append(loaded.command)
    return found


def _catalogue(sources: Sources) -> str:
    hints = param_hints()
    lines: list[str] = []
    for command in offered_commands(sources):
        params = [
            f"{p}: {hints.hint(p, t)}"
            for p, t in command.params.items()
            if p != ACTOR
        ]
        filled = f" ({'; '.join(params)})" if params else ""
        lines.append(f"{LIST}{command.name}: {command.description}{filled}")
    return "\n".join(lines)


def _choice_labels(sources: Sources) -> str:
    lines: list[str] = []
    for name in sources.labels:
        options = sources.translator.options(name)
        lines.append(
            f"{name}: "
            + "; ".join(f"{o.name} ({o.description})" for o in options)
        )
    return "\n".join(lines)


def _persona(sources: Sources) -> str:
    card = sources.persona or {}
    return "\n".join(
        f"{section}: {' '.join(text.split())}" for section, text in card.items()
    )


def _refusal_story(sources: Sources, cause: Cause) -> str | None:
    """How a refused attempt reads in the story, from its command file."""
    loaded = sources.ruleset.commands.get(cause.command)
    for requires in loaded.command.requires if loaded else ():
        if requires.refused_as == cause.refusal:
            return requires.story
    return None


def _reacting_to(sources: Sources) -> str:
    turns = sources.state.turn_order
    reacting = turns.reacting if turns is not None else None
    if reacting is None or reacting.character != sources.actor:
        return ""
    who = _who(sources, reacting.source)
    cause = reacting.cause
    said = _said(sources)
    if cause is None:
        if reacting.trigger == Trigger.ADDRESSED:
            return _sentence(f"{who} has spoken to you.") + said
        return f"You saw {who} do harm."
    deed = _cause_words(sources, cause)
    if reacting.trigger != Trigger.ADDRESSED:
        return f"You saw {who} {deed}."
    if cause.refusal is None:
        return _sentence(f"{who} turned to you to {deed}.") + said
    story = _refusal_story(sources, cause)
    if story is not None:
        return _sentence(f"{who} asked to {deed} {story}.") + said
    return (
        _sentence(
            f"{who} tried to {deed}, but could not: {_words(cause.refusal)}."
        )
        + said
    )


def _said(sources: Sources) -> str:
    """The words spoken to the actor, quoted, when it is roleplay's turn."""
    if not sources.player_words:
        return ""
    return f' They said: "{sources.player_words}"'


def _arg(sources: Sources, value: str) -> str:
    """Names an argument: an entity by handle, a ref as its thing's."""
    if value in sources.state.entities:
        held = sources.state.holder_of(value) == sources.actor
        return ("your " if held else "") + handle_of(sources, value)
    owner, _, part = value.rpartition(".")
    if owner in sources.state.entities:
        return f"{handle_of(sources, owner)}'s {_words(part)}"
    return _words(value)


def _cause_words(sources: Sources, cause: Cause) -> str:
    args = [_arg(sources, v) for v in cause.args.values()]
    return " ".join([_words(cause.command), *args])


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
        f'{LIST}{handle_of(sources, line.speaker)}: "{line.words}"'
        for line in sources.lines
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
            f"{LIST}learned about {seen.handle}: {_tagged(f.text, f.handle)}"
            for f in seen.facts
            if f.ref not in old
        ]
        lines += [
            f"{LIST}learned: "
            + _tagged(
                f"{seen.handle}'s {k} is {v}", fact_handle(seen.handle, k)
            )
            for k, v in seen.disclosed.items()
            if f"{seen.entity}.{k}" not in old
        ]
    lines += [
        f"{LIST}learned about {k.about or 'the world'}: "
        + _tagged(k.text or f"{k.attribute} is {k.value}", k.handle)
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
