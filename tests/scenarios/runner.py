"""Plays a scenario file through the engine against the real content."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import Controller as ControlledBy
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import COMMAND, CommandResult, Engine
from tabletop_gm.pipeline.controllers import Controller
from tabletop_gm.pipeline.loop import run
from tabletop_gm.ruleset.content import initial_state, load_ruleset, load_world
from tabletop_gm.ruleset.yaml_loader import load_yaml
from tests.conftest import ROOT
from tests.stub_agent import gm_controllers


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor: str
    command: str
    args: dict[str, str] = Field(default_factory=dict[str, str])
    expect_refusal: str | None = None


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    world: str
    seed: int
    steps: list[Step]
    # Any: checked by the test that plays the scenario.
    expect: dict[str, Any] = Field(default_factory=dict[str, Any])


@dataclass
class Played:
    state: GameState
    results: list[CommandResult] = field(default_factory=list[CommandResult])
    refusals: list[tuple[int, str]] = field(
        default_factory=list[tuple[int, str]]
    )
    steps: list[CommandResult] = field(default_factory=list[CommandResult])
    engine: Engine | None = None


def load_scenario(path: Path) -> Scenario:
    return Scenario.model_validate(load_yaml(path))


class ScriptedPlayer:
    """Answers for the player characters with the scenario's steps, in
    order; a step for another actor waits for that actor's turn."""

    decided_by = None

    def __init__(self, steps: list[Step]) -> None:
        self.steps = steps
        self.given: list[int] = []

    @property
    def done(self) -> bool:
        return len(self.given) == len(self.steps)

    def choose(self, state: GameState, actor: str) -> CommandChoice | None:
        if self.done:
            return None
        step = self.steps[len(self.given)]
        if step.actor != actor:
            return None
        self.given.append(len(self.given))
        return CommandChoice(command=step.command, args=step.args)


def play(scenario: Scenario, dice: Dice | None = None) -> Played:
    """Plays the whole scenario through the pipeline loop (ADR 0032).

    Player commands come from the scenario file; GM characters use their
    controllers (behaviours, and the stub `gm_agent`).
    """
    world = load_world(ROOT / "content/worlds" / scenario.world)
    ruleset = load_ruleset(ROOT / "content/rulesets" / world.info.ruleset)
    engine = Engine(ruleset, world)
    dice = dice or Dice(seed=scenario.seed)
    # The world's load reveals what each character sees (ADR 0037).
    started = engine.begin(initial_state(world), dice)
    state = started.state
    player = ScriptedPlayer(scenario.steps)
    controllers: dict[str, Controller] = {
        **gm_controllers(state, ruleset),
        **{
            e.id: player
            for e in state.entities.values()
            if e.controller == ControlledBy.PLAYER
        },
    }

    def finished(now: GameState) -> bool:
        turn = engine.whose_turn(now)
        return player.done and (
            turn is None
            or now.get(turn.actor).controller == ControlledBy.PLAYER
        )

    ran = run(engine, state, controllers, dice, until=finished)
    played = Played(
        state=ran.state, results=[started, *ran.results], engine=engine
    )
    # Each step the player gave yields one result with no behaviour named
    # and either a refusal or a recorded command; end_turn results have
    # neither.
    mine = [
        r
        for r in ran.results
        if r.decided_by is None
        and (r.refusal is not None or any(e.type == COMMAND for e in r.events))
    ]
    assert len(mine) == len(player.given)
    played.steps = mine
    played.refusals = [
        (index, r.refusal.reason)
        for index, r in zip(player.given, mine, strict=True)
        if r.refusal is not None
    ]
    return played
