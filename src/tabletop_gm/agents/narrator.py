"""The narrator: what happened, told in the fiction (ADR 0034, ADR 0035).

Design: the narrator is the in-fiction voice. It reads a prose briefing
from the player's perspective with this message's results and writes the
narration in the session's style. In aside mode it answers a question to
the GM out of character, from what the player could know. Each reply is
checked for faithfulness, with one retry: no mechanics numbers, every GM
character's line quoted verbatim, no name or handle the player does not
know (M3 plan, T16).
"""

import re
from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.agents.call import Caller, call_role
from tabletop_gm.agents.prompt import PROMPT_FILE, build_prompt, load_prompt
from tabletop_gm.agents.styles import Style
from tabletop_gm.briefing.sources import Sources
from tabletop_gm.core.entity import EntityType

NARRATOR = "narrator"
"""The role's name in `roles.yaml`."""
ASIDE_PROMPT = "aside.yaml"
"""The narrator's aside-mode prompt, beside its `prompt.yaml`."""
LENGTH_TASK = "Write about {words} words."
"""The task line that carries a style's length budget."""
_NUMBER = re.compile(r"\d+")
_MACHINE_HANDLE = re.compile(r"\b[a-z]+_\d+\b")
"""A numbered handle such as `goblin_2`: never said in the story."""


class NarratorReply(BaseModel):
    """The narrator's form, in both modes.

    Attributes:
        text: The narration, or the aside's answer.
    """

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)


def _numbers(texts: Iterable[str | None]) -> set[str]:
    return {n for t in texts if t for n in _NUMBER.findall(t)}


def disclosed_numbers(sources: Sources) -> set[str]:
    """Story numbers the player knows, which a narration may say.

    Design: mechanics numbers never reach the player; story numbers that
    were disclosed, such as a told price, may (ADR 0035 amendment).

    Args:
        sources: The narrator's sources, from the player's perspective.

    Returns:
        Every number in what the player knows, as digits.
    """
    view = sources.view
    texts: list[str | None] = []
    for seen in view.perception.entities:
        texts += [f.text for f in seen.facts]
        texts += [str(v) for v in seen.disclosed.values()]
    for known in view.known:
        texts += [known.text, None if known.value is None else str(known.value)]
    return _numbers(texts)


def unknown_names(sources: Sources) -> set[str]:
    """Names of characters whose name the player does not know.

    Design: a character's name is learned, usually by being told
    (ADR 0037); places and things are called what they are.

    Args:
        sources: The narrator's sources.

    Returns:
        Each such name.
    """
    known = {sources.actor} | {
        seen.entity
        for seen in sources.view.perception.entities
        if seen.name is not None
    }
    return {
        e.name
        for e in sources.state.entities.values()
        if e.type == EntityType.CHARACTER and e.name and e.id not in known
    }


def _unquoted(text: str, sources: Sources) -> str:
    """The narration without the characters' lines, which are theirs."""
    for line in sources.lines:
        text = text.replace(line.words, " ")
    return text


def narration_problem(text: str, sources: Sources) -> str | None:
    """Checks a narration or an aside for faithfulness.

    Args:
        text: What the narrator wrote.
        sources: Its briefing's sources.

    Returns:
        What is wrong, for the retry; None if it is faithful.
    """
    missing = [s.words for s in sources.lines if s.words not in text]
    if missing:
        return f'quote every line exactly as spoken: "{missing[0]}"'
    told = _unquoted(text, sources)
    ids = [e for e in sources.state.entities if e in told]
    handles = [h for h in sources.view.fact_handles() if "." in h and h in told]
    machine = _MACHINE_HANDLE.findall(told)
    if ids or handles or machine:
        found = (ids + handles + machine)[0]
        return f"say what things are, never their handles: '{found}'"
    numbers = set(_NUMBER.findall(told)) - disclosed_numbers(sources)
    if numbers:
        return f"no numbers from the game's rules: {sorted(numbers)}"
    for name in sorted(unknown_names(sources)):
        if re.search(rf"\b{re.escape(name)}\b", told):
            return f"the player does not know the name '{name}'"
    return None


def _write(
    caller: Caller,
    sources: Sources,
    message_id: str | None,
    file: str,
    extra: Iterable[str] = (),
    task: str | None = None,
) -> str:
    version = caller.roles.role(NARRATOR).version
    config = load_prompt(NARRATOR, version, file=file, extra=tuple(extra))
    prompt = build_prompt(config, sources, task)
    reply = call_role(
        caller,
        NARRATOR,
        NarratorReply,
        prompt.messages,
        message_id,
        check=lambda r: narration_problem(r.text, sources),
        over_budget=prompt.over_budget,
    )
    return reply.text.strip()


def narrate(
    caller: Caller,
    sources: Sources,
    style: Style,
    message_id: str | None = None,
) -> str:
    """Tells what happened this message, in a style.

    Args:
        caller: The session's role caller.
        sources: The player's sources, with what happened, the lines
            spoken and the steps left.
        style: The session's narration style.
        message_id: The message it serves.

    Returns:
        The checked narration.

    Raises:
        AgentFailed: If both attempts were unusable.
    """
    return _write(
        caller,
        sources,
        message_id,
        PROMPT_FILE,
        style.instructions,
        LENGTH_TASK.format(words=style.words),
    )


def answer_aside(
    caller: Caller, sources: Sources, message_id: str | None = None
) -> str:
    """Answers a question to the GM, out of character (ADR 0035 amendment).

    Args:
        caller: The session's role caller.
        sources: The player's sources, with the question as the player's
            words.
        message_id: The message it serves.

    Returns:
        The checked answer.

    Raises:
        AgentFailed: If both attempts were unusable.
    """
    return _write(caller, sources, message_id, ASIDE_PROMPT)
