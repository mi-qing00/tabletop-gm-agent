"""The engine: the one way a command runs (ADR 0026, ADR 0030).

Given an actor and a command, the engine resolves it completely
(rolls, rules, state changes, resolution labels) with no model involved. The
pipeline (M4), tests and replays all drive it through `Engine.execute` and
`Engine.next_turn`.
"""

from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.behaviours import BEHAVIOURS
from tabletop_gm.core.combat import Combat
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import Controller
from tabletop_gm.core.events import Event, Versions
from tabletop_gm.core.resolution import Resolution
from tabletop_gm.core.state import GameState, UnknownEntity
from tabletop_gm.core.transaction import CommandTransaction
from tabletop_gm.effects.base import EFFECTS, HARMFUL, TARGET, Refusal
from tabletop_gm.effects.commands import instantiate
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.interpreter import TreeRefused, resolutions_in, run
from tabletop_gm.effects.move import spent_by
from tabletop_gm.effects.tree import (
    BadTree,
    Leaf,
    Node,
    Resolve,
    Sequence,
    parse_tree,
)
from tabletop_gm.procedures.base import PROCEDURES, ProcedureTable
from tabletop_gm.procedures.combat import (
    apply_combat_rules,
    can_act,
    next_turn,
)
from tabletop_gm.ruleset.commands import ACTOR, BindingFailed, CommandFile
from tabletop_gm.ruleset.content import Ruleset, World
from tabletop_gm.ruleset.stats import speed
from tabletop_gm.validate.policies import policy_for

# Importing from effects, procedures and behaviours runs their package
# __init__, which registers every built-in.

COMMAND = "command"
"""The type of event recording which command ran, by whom, with what."""
DECISION = "decision"
"""The type of event recording which behaviour chose a creature's command."""
NOT_ALLOWED = "not_allowed"
"""The refusal reason when a policy forbids a command."""
FORBID = "forbid"
TURN_END = "turn.end"
"""The type of event recording that a creature's combat turn ended."""
# A safety stop for `next_turn`: no fight needs this many creature steps
# before a player is up again.
_MAX_STEPS = 100


class CombatView(BaseModel):
    """Whose combat turn it is and what they may still do.

    Attributes:
        current: The actor whose turn it is.
        round: The round, from 1.
        feet_left: Feet of movement left this turn.
        may_act: Whether the action is left.
    """

    model_config = ConfigDict(frozen=True)

    current: str
    round: int
    feet_left: int
    may_act: bool

    @classmethod
    def of(cls, combat: Combat | None) -> "CombatView | None":
        """Summarises a combat.

        Args:
            combat: The fight in progress, if any.

        Returns:
            Its view, or None when there is no fight.
        """
        if combat is None:
            return None
        return cls(
            current=combat.current,
            round=combat.round,
            feet_left=combat.used.feet_left,
            may_act=combat.used.may_act,
        )


class CommandResult(BaseModel):
    """What one call into the engine did.

    Attributes:
        state: The state after; the very object passed in on a refusal.
        events: The events recorded; none on a refusal.
        resolutions: One record per resolution, in order (ADR 0026).
        refusal: Why nothing happened, if it was refused.
        combat: Whose turn it is and what they may still do, in combat.
        decided_by: The behaviour that chose the command, on creature turns.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    state: GameState
    events: list[Event] = Field(default_factory=list[Event])
    resolutions: list[Resolution] = Field(default_factory=list[Resolution])
    refusal: Refusal | None = None
    combat: CombatView | None = None
    decided_by: str | None = None


def _refuse(state: GameState, reason: str, message: str) -> CommandResult:
    return CommandResult(
        state=state,
        refusal=Refusal(reason=reason, message=message),
        combat=CombatView.of(state.combat),
    )


class Engine:
    """Runs commands against a state, one transaction each."""

    def __init__(
        self,
        ruleset: Ruleset,
        world: World,
        versions: Versions | None = None,
    ) -> None:
        """Builds the engine, checking the content it will run.

        Args:
            ruleset: The ruleset, with its commands.
            world: The world; its creatures' behaviours must exist.
            versions: Stamped on events; taken from the content if None.

        Raises:
            ValueError: If a creature names an unknown behaviour or an
                command's tree is not a valid effect tree.
        """
        self.ruleset = ruleset
        self.world = world
        self.versions = versions or Versions(
            ruleset=ruleset.version, world=world.info.version
        )
        self._procedures = ProcedureTable()
        for loaded in world.entities:
            name = loaded.entity.behaviour
            if name is not None and name not in BEHAVIOURS:
                raise ValueError(
                    f"{loaded.path}: behaviour '{name}' is not registered "
                    f"{BEHAVIOURS.names()}"
                )
        for loaded in ruleset.commands.values():
            try:
                parse_tree(loaded.command.tree)
            except BadTree as error:
                raise ValueError(f"{loaded.path}: {error}") from None

    def execute(
        self,
        state: GameState,
        actor: str,
        command: str,
        args: Mapping[str, str],
        dice: Dice,
        *,
        decided_by: str | None = None,
    ) -> CommandResult:
        """Runs one command, whole or not at all.

        Instantiates the command, checks its cost against the combat turn,
        asks the policy hook, runs the tree in a `CommandTransaction`, applies
        the combat start and end rules, then commits; any refusal rolls
        back (ADR 0005, 0026).

        Args:
            state: The state before; never changed.
            actor: Who acts.
            command: The command's name.
            args: Its arguments besides `actor`.
            dice: The dice for this command.
            decided_by: The behaviour that chose it, for creature turns
                (ADR 0025).

        Returns:
            The new state, events and resolutions; or, on a refusal, the
            original state object, no events and the refusal.
        """
        loaded = self.ruleset.commands.get(command)
        if loaded is None:
            return _refuse(
                state, "unknown_command", f"no command named {command!r}"
            )
        authored = loaded.command
        try:
            acting = state.get(actor)
        except UnknownEntity:
            return _refuse(state, "unknown_entity", f"there is no {actor}")
        if not can_act(acting):
            return _refuse(state, "actor_defeated", f"{acting.name} cannot act")
        combat = state.combat
        in_turn = combat is not None and actor in combat.order
        if combat is not None and in_turn:
            if combat.current != actor:
                return _refuse(
                    state, "not_your_turn", f"it is {combat.current}'s turn"
                )
            reason = combat.used.refusal(authored.cost)
            if reason is not None:
                return _refuse(
                    state, reason, f"{acting.name} has no {authored.cost} left"
                )
        bound = {**args, ACTOR: actor}
        try:
            tree = instantiate(authored, bound, state)
        except BindingFailed as failed:
            return _refuse(state, failed.reason, str(failed))
        refusal = self._policy(state, actor, authored, tree)
        if refusal is not None:
            return CommandResult(
                state=state, refusal=refusal, combat=CombatView.of(combat)
            )
        return self._run(
            state, authored, bound, tree, dice, decided_by, in_turn
        )

    def _policy(
        self, state: GameState, actor: str, command: CommandFile, tree: Node
    ) -> Refusal | None:
        """Decides whether policy allows the command, before anything runs.

        Each target of a harmful effect or procedure in the tree is checked
        with `policy_for`; a forbidden one refuses the whole command, so it
        changes nothing and cannot start combat (ADR 0012, ADR 0026).

        Args:
            state: The state before.
            actor: Who acts.
            command: The command.
            tree: Its instantiated tree.

        Returns:
            A `not_allowed` refusal, or None if the command may run.
        """
        # TODO(qing): M3 - replace with the validator (ADR 0012).
        for target in harmful_targets(tree):
            if target not in state.entities:
                continue  # the effect or procedure refuses unknown targets
            entity = state.get(target)
            value = policy_for(entity, HARMFUL, self.ruleset, self.world)
            if value == FORBID:
                return Refusal(
                    reason=NOT_ALLOWED,
                    message=f"{command.name} against {entity.name} is not "
                    "allowed",
                    constraint=f"policy {HARMFUL}: {FORBID}",
                    details={"target": target, "policy": HARMFUL},
                )
        return None

    def _run(
        self,
        state: GameState,
        command: CommandFile,
        args: Mapping[str, str],
        tree: Node,
        dice: Dice,
        decided_by: str | None,
        in_turn: bool,
    ) -> CommandResult:
        actor = args[ACTOR]
        tx = CommandTransaction(state, dice, self.versions, actor=actor)
        ctx = EffectContext.within(tx.context, self.ruleset, self._procedures)
        if decided_by is not None:
            ctx.record(
                DECISION,
                {
                    "actor": actor,
                    "behaviour": decided_by,
                    "command": command.name,
                },
            )
        ctx.record(
            COMMAND,
            {"actor": actor, "command": command.name, "args": dict(args)},
        )
        try:
            run(tree, ctx)
        except TreeRefused as refused:
            original = tx.rollback()
            return CommandResult(
                state=original,
                refusal=refused.refusal,
                combat=CombatView.of(original.combat),
            )
        combat = ctx.state.combat
        if in_turn and combat is not None:
            # Design: movement is spent in feet as the moves record them;
            # a dash adds the actor's speed again (ADR 0024).
            granted = (
                speed(ctx.state.get(actor), self.ruleset)
                if command.grants_move
                else 0
            )
            used = combat.used.spend(
                command.cost,
                feet=spent_by(ctx.events, actor),
                granted=granted,
            )
            ctx.state.combat = combat.model_copy(update={"used": used})
            if used.done or command.ends_turn:
                next_turn(ctx)
        apply_combat_rules(ctx, actor, list(ctx.events))
        resolutions = resolutions_in(ctx)
        committed = tx.commit()
        return CommandResult(
            state=committed.state,
            events=committed.events,
            resolutions=resolutions,
            combat=CombatView.of(committed.state.combat),
        )

    def next_turn(self, state: GameState, dice: Dice) -> list[CommandResult]:
        """Runs creature turns until a player is up or combat ends.

        Each creature's behaviour picks its commands one at a time; they run
        through `execute`. Its turn ends when the behaviour picks nothing, picks
        something its turn can't pay for, or is refused. A refusal is
        returned, not dropped, with the behaviour that chose the command
        (ADR 0025).

        Args:
            state: The state before.
            dice: The dice for these turns.

        Returns:
            One `CommandResult` per command, per refused command and per ended
            turn, in order; the last one's state is the newest. Empty if it
            is a player's turn or there is no fight.
        """
        results: list[CommandResult] = []
        for _ in range(_MAX_STEPS):
            combat = state.combat
            if combat is None or not self._players_can_act(state, combat):
                break
            creature = state.get(combat.current)
            if creature.controller == Controller.PLAYER:
                break
            step = self._creature_step(state, combat, creature.id, dice)
            results += step
            state = step[-1].state
        return results

    def _players_can_act(self, state: GameState, combat: Combat) -> bool:
        return any(
            state.get(e).controller == Controller.PLAYER
            and can_act(state.get(e))
            for e in combat.order
        )

    def _creature_step(
        self, state: GameState, combat: Combat, creature: str, dice: Dice
    ) -> list[CommandResult]:
        name = state.get(creature).behaviour
        choice = BEHAVIOURS.get(name)(state, creature) if name else None
        if choice is None or self._out_of_budget(combat, choice.command):
            return [self._end_creature_turn(state, creature, dice)]
        result = self.execute(
            state,
            creature,
            choice.command,
            choice.args,
            dice,
            decided_by=name,
        ).model_copy(update={"decided_by": name})
        if result.refusal is None:
            return [result]
        # Design: the refusal is returned so a behaviour that keeps choosing
        # illegal commands shows up, and the turn still ends (ADR 0025).
        return [result, self._end_creature_turn(state, creature, dice)]

    def _out_of_budget(self, combat: Combat, command: str) -> bool:
        """Whether the turn has nothing left to pay for a command with.

        Running out of movement or the action is how a creature's turn
        normally ends, so it is not reported as a refusal.
        """
        loaded = self.ruleset.commands.get(command)
        if loaded is None:
            return False
        return combat.used.refusal(loaded.command.cost) is not None

    def _end_creature_turn(
        self, state: GameState, creature: str, dice: Dice
    ) -> CommandResult:
        tx = CommandTransaction(
            state, dice, self.versions, actor=creature, is_command=False
        )
        ctx = EffectContext.within(tx.context, self.ruleset, self._procedures)
        ctx.record(TURN_END, {"actor": creature})
        next_turn(ctx)
        committed = tx.commit()
        return CommandResult(
            state=committed.state,
            events=committed.events,
            combat=CombatView.of(committed.state.combat),
        )


def harmful_targets(tree: Node) -> list[str]:
    """Returns the target of every harmful effect or procedure in a tree.

    Both branches of a resolution are included: the stakes are fixed before
    the roll, so a forbidden target is refused whichever way it goes.

    Args:
        tree: An instantiated effect tree.

    Returns:
        Target ids in tree order, without repeats.
    """
    found: list[str] = []
    for node in _nodes(tree):
        if isinstance(node, Leaf):
            harmful = node.effect in EFFECTS and (
                HARMFUL in EFFECTS.get(node.effect).categories
            )
        else:
            harmful = node.procedure in PROCEDURES and (
                HARMFUL in PROCEDURES.get(node.procedure).categories
            )
        target = node.params.get(TARGET)
        if harmful and isinstance(target, str) and target not in found:
            found.append(target)
    return found


def _nodes(tree: Node) -> list[Leaf | Resolve]:
    match tree:
        case Sequence(steps=steps):
            return [node for step in steps for node in _nodes(step)]
        case Leaf():
            return [tree]
        case Resolve():
            branches = (
                tree.on_success,
                tree.on_failure,
                tree.on_critical_success,
                tree.on_critical_failure,
            )
            return [tree] + [
                node
                for branch in branches
                if branch is not None
                for node in _nodes(branch)
            ]
