"""Plays a scenario file through the engine against the real content."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import Controller
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import CommandResult, Engine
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
    combat = played.state.combat
    if combat is None:
        return
    if played.state.get(combat.current).controller == Controller.PLAYER:
        return
    for result in engine.next_turn(played.state, dice):
        played.results.append(result)
        played.state = result.state
