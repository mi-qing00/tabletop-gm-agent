"""Plays a scenario file through the engine against the real content."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import Controller
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import CommandResult, Engine
from tabletop_gm.pipeline.controllers import behaviour_controllers
from tabletop_gm.pipeline.loop import run
from tabletop_gm.ruleset.content import initial_state, load_ruleset, load_world
from tabletop_gm.ruleset.yaml_loader import load_yaml
from tests.conftest import ROOT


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


def load_scenario(path: Path) -> Scenario:
    return Scenario.model_validate(load_yaml(path))


def play(scenario: Scenario, dice: Dice | None = None) -> Played:
    world = load_world(ROOT / "content/worlds" / scenario.world)
    ruleset = load_ruleset(ROOT / "content/rulesets" / world.info.ruleset)
    engine = Engine(ruleset, world)
    dice = dice or Dice(seed=scenario.seed)
    played = Played(state=initial_state(world))
    for index, step in enumerate(scenario.steps):
        _creature_turns(engine, played, dice)
        result = engine.execute(
            played.state, step.actor, step.command, step.args, dice
        )
        played.results.append(result)
        if result.refusal is not None:
            played.refusals.append((index, result.refusal.reason))
        played.state = result.state
    _creature_turns(engine, played, dice)
    return played


def _creature_turns(engine: Engine, played: Played, dice: Dice) -> None:
    """Runs GM turns through the pipeline loop until a player is up."""

    def players_turn(state: GameState) -> bool:
        turn = engine.whose_turn(state)
        return (
            turn is not None
            and state.get(turn.actor).controller == Controller.PLAYER
        )

    controllers = behaviour_controllers(played.state, engine.ruleset)
    ran = run(engine, played.state, controllers, dice, players_turn)
    played.results += ran.results
    played.state = ran.state
