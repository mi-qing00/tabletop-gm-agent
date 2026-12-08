"""Renders every role's briefing at chosen moments of a scenario.

Usage:
    python -m tabletop_gm.briefings --scenario v5 [--at name=steps ...]

Plays the scenario's steps one message each with the stub GM agent, then
writes `test-results/briefings/<moment>/<role>.md` and a size report
(M3 plan, T10). A moment is how many messages have been played. A stress
moment adds a crowded room to the start, to size the blocks at their
worst.

Design: this is a review tool, not the message pipeline; it plays
messages with the same loop and transcript the pipeline uses, but no
agent is called and nothing is narrated (ADR 0035 amendment).
"""

import argparse
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.agents.prompt import Prompt, build_prompt, load_prompt
from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.briefing.renderers import handle_of
from tabletop_gm.briefing.sources import Happened, Sources, perspective_of
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import LOCATION, Entity, EntityType
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import COMMAND, CommandResult
from tabletop_gm.observe.clock import FixedClock
from tabletop_gm.pipeline.controllers import GM_AGENT, Choice, Controller
from tabletop_gm.pipeline.loop import run
from tabletop_gm.pipeline.session import Session, start_session
from tabletop_gm.pipeline.stub_agent import gm_controllers
from tabletop_gm.pipeline.transcript import Entry, Step, present_at
from tabletop_gm.ruleset.commands import ACTOR
from tabletop_gm.ruleset.content import Ruleset, initial_state
from tabletop_gm.ruleset.translate import Translator
from tabletop_gm.ruleset.yaml_loader import load_yaml

SCENARIOS = Path("tests/scenarios")
"""Where scenario files live, as `<name>_<title>.yaml`."""
WORLDS = Path("content/worlds")
"""Where worlds live."""
OUT = Path("test-results/briefings")
"""Where snapshots are written."""
SIZE_REPORT = "size_report.md"
"""The size report's file name, in `OUT`."""
INTERPRETER = "interpreter"
ROLEPLAY = "roleplay"
NARRATOR = "narrator"
ROLES = (INTERPRETER, ROLEPLAY, NARRATOR)
"""The roles briefed, in report order."""
VERSION = "v1"
"""The prompt version rendered."""
RECENT = 5
"""Transcript entries in the `recent` block."""
STRESS = "stress"
"""The crowded room's moment."""
STRESS_CHARACTERS = 10
STRESS_ITEMS = 15
"""How crowded the stress room is (M3 plan, T10)."""
STRESS_HP = 4
"""The stress room's characters' hit points; never rendered."""
STRESS_NOUNS = ("villager", "guard", "child", "farmer", "priest")
STRESS_THINGS = ("basket", "lantern", "rope", "bucket", "sack")
"""Nouns for the stress room's characters and items, in turn."""
STRESS_SPACING = 5
"""Feet between stress placements, one square."""
STRESS_ROW = (15, 10)
"""Where the stress room's first row starts, in feet."""
STRESS_PER_ROW = 10
"""Placements per row in the stress room."""
DEFAULT_MOMENTS: Mapping[str, Mapping[str, int]] = {
    "v5": {
        "square": 0,
        "odo": 3,
        "gate": 7,
        "cave": 9,
        "combat": 12,
    }
}
"""Messages played before each moment, by scenario (M3 plan, T10)."""
FIXED_TIME = "2026-01-01T00:00:00.000Z"
FIXED_SESSION = "briefings"
"""The clock the review session runs on, so snapshots are stable."""


class ScenarioStep(BaseModel):
    """One message of a scenario: a player command."""

    model_config = ConfigDict(extra="ignore")

    actor: str
    command: str
    args: dict[str, str] = Field(default_factory=dict[str, str])


class Scenario(BaseModel):
    """The parts of a scenario file a review run needs."""

    model_config = ConfigDict(extra="ignore")

    world: str
    seed: int
    steps: list[ScenarioStep]


class _Says:
    """The player for one message: one choice, then nothing."""

    decided_by = None

    def __init__(self, choice: CommandChoice) -> None:
        self.choice: CommandChoice | None = choice

    def choose(self, state: GameState, actor: str) -> CommandChoice | None:
        del state, actor
        choice, self.choice = self.choice, None
        return choice


class _Watching:
    """Wraps a GM agent's controller to keep the state it reacted in."""

    decided_by = GM_AGENT

    def __init__(self, inner: Controller, seen: dict[str, GameState]) -> None:
        self.inner = inner
        self.seen = seen

    def choose(self, state: GameState, actor: str) -> Choice:
        turns = state.turn_order
        if turns is not None and turns.reacting is not None:
            self.seen[actor] = state
        return self.inner.choose(state, actor)


@dataclass
class Played:
    """One played message.

    Attributes:
        step: The player's command.
        words: What the player said, synthesised from the command.
        before: The state before.
        after: The state after.
        results: The engine's results.
        reacted: The state each GM agent reacted in, by character.
    """

    step: ScenarioStep
    words: str
    before: GameState
    after: GameState
    results: list[CommandResult]
    reacted: dict[str, GameState] = field(default_factory=dict[str, GameState])


@dataclass(frozen=True)
class Briefed:
    """One rendered briefing.

    Attributes:
        moment: The moment's name.
        role: The role.
        actor: Whom it was rendered for, an author id; for the file
            name of roleplay sections only, never inside a briefing.
        heading: What the snapshot calls it.
        prompt: The built prompt.
    """

    moment: str
    role: str
    actor: str
    heading: str
    prompt: Prompt


def player_words(state: GameState, step: ScenarioStep, ruleset: Ruleset) -> str:
    """Says a command as a player might, naming things by their handles.

    Args:
        state: The state before the command.
        step: The command.
        ruleset: The ruleset in play.

    Returns:
        The words, with no author id in them.
    """
    tr = Translator(ruleset)
    sources = Sources(
        state=state,
        ruleset=ruleset,
        translator=tr,
        view=perspective_of(state, step.actor, tr),
    )
    said = [
        handle_of(sources, v) if v in state.entities else v
        for k, v in step.args.items()
        if k != ACTOR
    ]
    return " ".join(["I", step.command.replace("_", " "), *said]) + "."


def play(session: Session, steps: Sequence[ScenarioStep]) -> list[Played]:
    """Plays each step as one message.

    Args:
        session: A started session.
        steps: The player's commands.

    Returns:
        One record per message.
    """
    ruleset = session.engine.ruleset
    played: list[Played] = []
    for step in steps:
        message = session.next_message_id()
        before = session.state
        reacted: dict[str, GameState] = {}
        controllers: dict[str, Controller] = {
            actor: _Watching(c, reacted) if c.decided_by == GM_AGENT else c
            for actor, c in gm_controllers(before, ruleset).items()
        }
        controllers[session.player] = _Says(
            CommandChoice(command=step.command, args=step.args)
        )
        words = player_words(before, step, ruleset)
        ran = run(
            session.engine,
            before,
            controllers,
            session.dice,
            message=message,
            grids=session.grids,
        )
        session.record(ran.results)
        location, present = present_at([before, ran.state], session.player)
        refused = next((r for r in ran.results if r.refusal), None)
        session.transcript.add(
            Entry(
                message_id=message,
                player=session.player,
                text=words,
                steps=[
                    Step(
                        command=step.command,
                        args=step.args,
                        refusal=refused.refusal.reason
                        if refused and refused.refusal
                        else None,
                    )
                ],
                location=location,
                present=present,
            )
        )
        played.append(
            Played(step, words, before, ran.state, ran.results, reacted)
        )
    return played


def happened(played: Played, player: str) -> list[Happened]:
    """Lists the commands of one message, for the narrator.

    Args:
        played: The message.
        player: The player character.

    Returns:
        The player's refused command, if refused, then every command run,
        reactions included, in order.
    """
    done: list[Happened] = []
    for result in played.results:
        if result.refusal is not None and result.decided_by is None:
            done.append(
                Happened(
                    actor=player,
                    command=played.step.command,
                    args=dict(played.step.args),
                    refusal=result.refusal.reason,
                    result=result,
                )
            )
        for each in [result, *result.reactions]:
            for event in each.events:
                if event.type != COMMAND:
                    continue
                args = {
                    k: str(v)
                    for k, v in event.data["args"].items()
                    if k != ACTOR
                }
                done.append(
                    Happened(
                        actor=str(event.data["actor"]),
                        command=str(event.data["command"]),
                        args=args,
                        result=each,
                    )
                )
    return done


def _gm_agents(state: GameState) -> list[str]:
    return sorted(
        e.id for e in state.entities.values() if e.controller == GM_AGENT
    )


def brief_moment(
    session: Session,
    played: Sequence[Played],
    moment: str,
    count: int,
    states: Sequence[GameState],
) -> list[Briefed]:
    """Renders every role's briefing after `count` messages.

    Args:
        session: The session the messages were played in.
        played: Every played message.
        moment: The moment's name.
        count: Messages played before it.
        states: The state after each count of messages, from 0.

    Returns:
        The interpreter's (for the next message), the narrator's (for the
        last message) and one roleplay briefing per GM agent with the
        player, or that reacted in the last message.
    """
    ruleset = session.engine.ruleset
    tr = Translator(ruleset)
    player = session.player
    state = states[count]
    # Entries are added one per message, so the first `count` are those
    # played before the moment.
    seen = session.transcript.entries[:count]

    def recent(actor: str) -> list[Entry]:
        return [e for e in seen if e.witnessed_by(actor)][-RECENT:]

    def sources(actor: str, at: GameState, **more: object) -> Sources:
        return Sources(
            state=at,
            ruleset=ruleset,
            translator=tr,
            view=perspective_of(at, actor, tr),
            recent=recent(actor),
            turn=session.engine.whose_turn(at),
            **more,  # pyright: ignore[reportArgumentType]
        )

    out: list[Briefed] = []
    upcoming = played[count] if count < len(played) else None
    config = load_prompt(INTERPRETER, VERSION)
    out.append(
        Briefed(
            moment,
            INTERPRETER,
            player,
            "the player's character",
            build_prompt(
                config,
                sources(
                    player,
                    state,
                    player_words=upcoming.words if upcoming else None,
                ),
            ),
        )
    )
    last = played[count - 1] if count else None
    config = load_prompt(ROLEPLAY, VERSION)
    here = state.location_of(player)
    agents = [
        a
        for a in _gm_agents(state)
        if (last and a in last.reacted) or state.location_of(a) == here
    ]
    for actor in agents:
        at = last.reacted.get(actor, state) if last else state
        out.append(
            Briefed(
                moment,
                ROLEPLAY,
                actor,
                f"a GM character ({state.get(actor).noun})",
                build_prompt(
                    config,
                    sources(
                        actor,
                        at,
                        happened=happened(last, player) if last else (),
                    ),
                ),
            )
        )
    config = load_prompt(NARRATOR, VERSION)
    out.append(
        Briefed(
            moment,
            NARRATOR,
            player,
            "the last message",
            build_prompt(
                config,
                sources(
                    player,
                    state,
                    happened=happened(last, player) if last else (),
                    before_view=perspective_of(last.before, player, tr)
                    if last
                    else None,
                ),
            ),
        )
    )
    return out


def crowd(state: GameState, location: str) -> GameState:
    """Adds a crowd to a location, to size the blocks at their worst.

    Args:
        state: The state.
        location: Where the crowd goes.

    Returns:
        A copy with `STRESS_CHARACTERS` characters and `STRESS_ITEMS`
        items placed in the location.
    """
    crowded = state.model_copy(deep=True)
    x0, y0 = STRESS_ROW
    places = [
        (
            x0 + STRESS_SPACING * (n % STRESS_PER_ROW),
            y0 + STRESS_SPACING * (n // STRESS_PER_ROW),
        )
        for n in range(STRESS_CHARACTERS + STRESS_ITEMS)
    ]
    for n in range(STRESS_CHARACTERS):
        noun = STRESS_NOUNS[n % len(STRESS_NOUNS)]
        crowded.add(
            Entity(
                id=f"npc.stress_{n}",
                type=EntityType.CHARACTER,
                name=f"the {noun}",
                noun=noun,
                attributes={
                    "hp": STRESS_HP,
                    "max_hp": STRESS_HP,
                    "attitude": "neutral",
                },
                relations={LOCATION: location},
                position=places[n],
            )
        )
    for n in range(STRESS_ITEMS):
        noun = STRESS_THINGS[n % len(STRESS_THINGS)]
        crowded.add(
            Entity(
                id=f"item.stress_{n}",
                type=EntityType.ITEM,
                name=f"a {noun}",
                noun=noun,
                relations={LOCATION: location},
                position=places[STRESS_CHARACTERS + n],
            )
        )
    return crowded


def write_snapshots(briefed: Sequence[Briefed], out: Path) -> None:
    """Writes one file per moment and role.

    Args:
        briefed: Every rendered briefing.
        out: The folder to write under.
    """
    files: dict[Path, list[str]] = {}
    for b in briefed:
        path = out / b.moment / f"{b.role}.md"
        files.setdefault(path, [f"# {b.role} at {b.moment}\n"]).append(
            f"## Briefing for {b.heading}\n\n"
            f"### System\n\n{b.prompt.system or '(written from T11)'}\n\n"
            f"### User\n\n{b.prompt.user}\n"
        )
    for path, parts in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(parts), encoding="utf-8")


def size_report(briefed: Sequence[Briefed]) -> str:
    """Tabulates tokens per block, per role, per moment.

    Args:
        briefed: Every rendered briefing.

    Returns:
        The report, as Markdown; a block over its budget is marked.
    """
    lines = [
        "# Briefing size report",
        "",
        "Tokens are characters / 4. **Bold** is over the block's budget.",
        "",
        "| moment | role | for | block | tokens | budget |",
        "| --- | --- | --- | --- | ---: | ---: |",
    ]
    for b in briefed:
        for size in b.prompt.sizes:
            tokens = f"**{size.tokens}**" if size.over else str(size.tokens)
            lines.append(
                f"| {b.moment} | {b.role} | {b.heading} | {size.name} "
                f"| {tokens} | {size.budget} |"
            )
        total = sum(s.tokens for s in b.prompt.sizes)
        lines.append(
            f"| {b.moment} | {b.role} | {b.heading} | *total* | {total} | |"
        )
    return "\n".join(lines) + "\n"


def scenario_path(name: str, root: Path = SCENARIOS) -> Path:
    """Finds a scenario file by its short name.

    Args:
        name: For example `v5`.
        root: The scenarios folder.

    Returns:
        The file.

    Raises:
        FileNotFoundError: If no single file matches.
    """
    found = sorted(root.glob(f"{name}_*.yaml"))
    if len(found) != 1:
        raise FileNotFoundError(f"no single scenario {name!r} in {root}")
    return found[0]


def render(
    name: str, moments: Mapping[str, int], out: Path = OUT
) -> list[Briefed]:
    """Plays a scenario and writes the snapshots and size report.

    Args:
        name: The scenario's short name.
        moments: Messages played before each moment, by name.
        out: The folder to write under.

    Returns:
        Every rendered briefing.
    """
    scenario = Scenario.model_validate(load_yaml(scenario_path(name)))
    with tempfile.TemporaryDirectory() as folder:
        session = start_session(
            WORLDS / scenario.world,
            sessions=Path(folder),
            clock=FixedClock(FIXED_TIME, FIXED_SESSION),
            seed=scenario.seed,
            git_commit="none",
        )
        start = session.state
        played = play(session, scenario.steps)
        states = [start, *(p.after for p in played)]
        briefed: list[Briefed] = []
        for moment, count in moments.items():
            briefed += brief_moment(session, played, moment, count, states)
        here = start.location_of(session.player)
        if here is not None:
            # The crowd is added before `begin`, so the actors see it as
            # they see everything at the start (ADR 0037).
            world = session.engine.world
            began = session.engine.begin(
                crowd(initial_state(world), here), Dice(seed=scenario.seed)
            )
            crowded = [began.state, *states[1:]]
            briefed += brief_moment(session, played, STRESS, 0, crowded)
    write_snapshots(briefed, out)
    (out / SIZE_REPORT).write_text(size_report(briefed), encoding="utf-8")
    return briefed


def _moment(text: str) -> tuple[str, int]:
    name, _, count = text.partition("=")
    return name, int(count)


def main(argv: Sequence[str] | None = None) -> None:
    """Runs the command line.

    Args:
        argv: The arguments; the process's if None.
    """
    parser = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0]
    )
    parser.add_argument("--scenario", default="v5")
    parser.add_argument(
        "--at",
        nargs="*",
        type=_moment,
        help="name=messages played; the scenario's defaults if omitted",
    )
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    moments = dict(args.at or DEFAULT_MOMENTS.get(args.scenario, {}))
    briefed = render(args.scenario, moments, args.out)
    print(f"{len(briefed)} briefings written to {args.out}")


if __name__ == "__main__":
    main()
