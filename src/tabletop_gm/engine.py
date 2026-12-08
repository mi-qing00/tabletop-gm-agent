"""The engine: the one way a command runs (ADR 0026, ADR 0032).

Given an actor and a command, the engine resolves it completely (rolls,
rules, state changes, resolution labels) with no model involved. It keeps
the turn order but never decides who answers for a character: the pipeline
asks controllers and drives `whose_turn`, `execute` and `end_turn`.
"""

from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import (
    AGENT,
    JOIN_COMBAT,
    Controller,
    Entity,
    EntityType,
)
from tabletop_gm.core.events import Event, Versions
from tabletop_gm.core.resolution import Resolution
from tabletop_gm.core.state import GameState, UnknownEntity
from tabletop_gm.core.transaction import CommandTransaction
from tabletop_gm.core.turns import Cause, Used
from tabletop_gm.effects.base import EFFECTS, HARMFUL, TARGET, Refusal
from tabletop_gm.effects.commands import instantiate
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.hooks import run_after_command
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
from tabletop_gm.procedures.base import (
    PROCEDURES,
    ProcedureTable,
    branch_problems,
)
from tabletop_gm.procedures.participation import (
    can_act,
    players,
    stop_where_combat_starts,
)
from tabletop_gm.procedures.triggers import fired, joiners, queue_reactions
from tabletop_gm.procedures.turns import (
    apply_mode_rules,
    end_turn,
    ensure_turns,
)
from tabletop_gm.ruleset.commands import (
    ACTOR,
    BindingFailed,
    CommandFile,
    Unmet,
    addressee,
    requires_problems,
    unmet_requirement,
)
from tabletop_gm.ruleset.content import Ruleset, World
from tabletop_gm.ruleset.manifest import load_modules
from tabletop_gm.ruleset.modes import (
    COMBAT,
    FREEFORM,
    MOVEMENT_RULES,
    NO_BUDGET,
    registry_problems,
)
from tabletop_gm.validate.policies import policy_for

# Importing from effects and procedures runs their package __init__, which
# registers every built-in.

COMMAND = "command"
"""The type of event recording which command ran, by whom, with what."""
COMMAND_REFUSED = "command.refused"
"""The type of event recording a refused attempt that addressed someone."""
DECISION = "decision"
"""The type of event recording which behaviour chose a command."""
NOT_ALLOWED = "not_allowed"
"""The refusal reason when a policy forbids a command."""
NOT_YOUR_TURN = "not_your_turn"
"""The refusal reason when someone acts out of turn."""
NOT_ON_MENU = "not_on_menu"
"""The refusal reason when a GM character uses a command not on its menu."""
FORBID = "forbid"
REACTION_REFUSED = "reaction.refused"
"""The type of event recording that a scripted reaction was refused."""
REACTS_TO = "reacts_to"
"""Recorded as `decided_by` for a scripted reaction, with its trigger."""
TURN_END = "turn.end"
"""The type of event recording that a turn ended."""


class TurnView(BaseModel):
    """Whose turn it is and what they may still do (ADR 0032).

    Attributes:
        actor: Whose turn it is.
        mode: The mode, e.g. "freeform" or "combat".
        round: The round in this mode, from 1.
        feet_left: Feet of movement left; None in a mode without a budget.
        actions_left: Actions left; None in a mode without a budget.
    """

    model_config = ConfigDict(frozen=True)

    actor: str
    mode: str
    round: int
    feet_left: int | None = None
    actions_left: int | None = None

    @classmethod
    def of(
        cls, mode: str, round_number: int, actor: str, used: Used | None
    ) -> "TurnView":
        """Builds a view.

        Args:
            mode: The mode.
            round_number: The round.
            actor: Whose turn it is.
            used: What the turn has spent, or None without a budget.

        Returns:
            The view.
        """
        return cls(
            actor=actor,
            mode=mode,
            round=round_number,
            feet_left=None if used is None else used.feet_left,
            actions_left=None if used is None else used.actions_left,
        )


class CommandResult(BaseModel):
    """What one call into the engine did.

    Attributes:
        state: The state after; on a refusal, the very object passed in,
            unless the refused attempt addressed someone who reacts.
        events: The events recorded; on a refusal, only the queued
            reaction of whoever the attempt addressed, if any.
        resolutions: One record per resolution, in order (ADR 0026).
        refusal: Why nothing happened, if it was refused.
        turn: Whose turn it is now; None if no player can act.
        decided_by: The behaviour that chose the command, if one did.
        reactions: The scripted reactions played after it, each as its
            own result, refused ones with their refusal (ADR 0033).
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    state: GameState
    events: list[Event] = Field(default_factory=list[Event])
    resolutions: list[Resolution] = Field(default_factory=list[Resolution])
    refusal: Refusal | None = None
    turn: TurnView | None = None
    decided_by: str | None = None
    reactions: list["CommandResult"] = Field(
        default_factory=list["CommandResult"]
    )


class Engine:
    """Runs commands against a state, one transaction each."""

    def __init__(
        self,
        ruleset: Ruleset,
        world: World,
        versions: Versions | None = None,
    ) -> None:
        """Builds the engine, checking the commands it will run.

        Args:
            ruleset: The ruleset, with its commands and modes.
            world: The world.
            versions: Stamped on events; taken from the content if None.

        Raises:
            ValueError: If a command's tree is not a valid effect tree,
                its `requires` holds no requirement or a `resolve` node's
                branches do not fit its procedure, a
                mode names an order or movement rule that is not
                registered, or a listed module cannot be loaded.
        """
        self.ruleset = ruleset
        self.world = world
        self.versions = versions or Versions(
            ruleset=ruleset.version, world=world.info.version
        )
        self._procedures = ProcedureTable()
        # A ruleset built in code skipped `load_ruleset`; loading is
        # idempotent, so its modules are registered either way (ADR 0038).
        load_modules(ruleset.modules)
        # Design: gm-lint reports these to authors; the engine refuses
        # them too, so a bad mode never reaches play (ADR 0032).
        problems = registry_problems(ruleset.modes)
        if problems:
            raise ValueError("; ".join(problems))
        for loaded in ruleset.commands.values():
            try:
                tree = parse_tree(loaded.command.tree)
            except BadTree as error:
                raise ValueError(f"{loaded.path}: {error}") from None
            problems = [
                *requires_problems(loaded.command),
                *branch_problems(tree),
            ]
            if problems:
                raise ValueError(f"{loaded.path}: {problems[0]}")

    def begin(self, state: GameState, dice: Dice) -> CommandResult:
        """Runs the modules' after_command hooks once on a loaded world.

        Design: what modules work out after each command must also hold
        before the first one, such as what each character sees on arrival
        (ADR 0037, ADR 0038). Bookkeeping, not a command: its events have
        no command id.

        Args:
            state: The world's initial state; never changed.
            dice: The dice, though no hook rolls them today.

        Returns:
            The new state and the hooks' events.
        """
        tx = CommandTransaction(state, dice, self.versions, is_command=False)
        ctx = EffectContext.within(tx.context, self.ruleset, self._procedures)
        run_after_command(ctx)
        committed = tx.commit()
        return CommandResult(
            state=committed.state,
            events=committed.events,
            turn=self.whose_turn(committed.state),
        )

    def whose_turn(self, state: GameState) -> TurnView | None:
        """Returns who acts now, in which mode, with what budget left.

        Before the first command, play is about to start in freeform with
        the first player character.

        Args:
            state: The state.

        Returns:
            The view; None if no player character can act.
        """
        turns = state.turn_order
        if turns is not None:
            return TurnView.of(
                turns.mode, turns.round, turns.current, turns.used
            )
        who = players(state)
        if not who:
            return None
        mode = self.ruleset.modes[FREEFORM]
        used = None
        if mode.budget != NO_BUDGET:
            rule = MOVEMENT_RULES.get(mode.budget.movement)
            used = Used(
                feet_allowed=rule(who[0], self.ruleset),
                actions_allowed=mode.budget.actions,
            )
        return TurnView.of(FREEFORM, 1, who[0].id, used)

    def _refuse(
        self, state: GameState, reason: str, message: str
    ) -> CommandResult:
        return CommandResult(
            state=state,
            refusal=Refusal(reason=reason, message=message),
            turn=self.whose_turn(state),
        )

    def execute(
        self,
        state: GameState,
        actor: str,
        command: str,
        args: Mapping[str, str],
        dice: Dice,
        *,
        decided_by: str | None = None,
        message: str | None = None,
    ) -> CommandResult:
        """Runs one command, whole or not at all.

        Checks it is the actor's turn, that a GM character has the command
        on its menu and that the mode's budget can pay, asks the policy
        hook, runs the tree in a `CommandTransaction`, checks triggers,
        spends the budget, ends the turn if it is spent, applies the mode
        changes, then commits; any refusal rolls back (ADR 0005, 0026,
        0032, 0033). Scripted reaction turns it leads to are played too.

        Args:
            state: The state before; never changed.
            actor: Who acts.
            command: The command's name.
            args: Its arguments besides `actor`.
            dice: The dice for this command.
            decided_by: The behaviour that chose it, if one did (ADR 0025).
            message: The player message being handled, stamped on every
                event, reactions' included (ADR 0040).

        Returns:
            The new state, events and resolutions; or, on a refusal, the
            original state object, no events and the refusal.
        """
        result = self._execute(
            state,
            actor,
            command,
            args,
            dice,
            decided_by=decided_by,
            message=message,
        )
        return self._play_scripted(result, dice, message)

    def _execute(
        self,
        state: GameState,
        actor: str,
        command: str,
        args: Mapping[str, str],
        dice: Dice,
        *,
        decided_by: str | None = None,
        message: str | None = None,
    ) -> CommandResult:
        """`execute` without playing scripted reaction turns after it."""
        loaded = self.ruleset.commands.get(command)
        if loaded is None:
            return self._refuse(
                state, "unknown_command", f"no command named {command!r}"
            )
        authored = loaded.command
        try:
            acting = state.get(actor)
        except UnknownEntity:
            return self._refuse(state, "unknown_entity", f"there is no {actor}")
        if not can_act(acting):
            return self._refuse(
                state, "actor_defeated", f"{acting.name} cannot act"
            )
        if not on_menu(acting, command):
            return self._refuse(
                state, NOT_ON_MENU, f"{acting.name} does not {command}"
            )
        turn = self.whose_turn(state)
        if turn is None or turn.actor != actor:
            whose = turn.actor if turn else "nobody"
            return self._refuse(state, NOT_YOUR_TURN, f"it is {whose}'s turn")
        used = state.turn_order.used if state.turn_order else None
        if used is not None:
            reason = used.refusal(authored.cost)
            if reason is not None:
                return self._refuse(
                    state, reason, f"{acting.name} has no {authored.cost} left"
                )
        bound = {**args, ACTOR: actor}
        try:
            tree = instantiate(authored, bound, state)
            unmet = unmet_requirement(authored, bound, state)
        except BindingFailed as failed:
            return self._refuse(state, failed.reason, str(failed))
        addressed = addressee(authored, bound, state)
        if unmet is not None:
            return self._unmet(
                state, command, args, actor, addressed, unmet, dice, message
            )
        refusal = self._policy(state, actor, authored, tree)
        if refusal is not None:
            return CommandResult(
                state=state, refusal=refusal, turn=self.whose_turn(state)
            )
        return self._run(
            state, authored, bound, addressed, tree, dice, decided_by, message
        )

    def _unmet(
        self,
        state: GameState,
        command: str,
        args: Mapping[str, str],
        actor: str,
        addressed: str | None,
        unmet: Unmet,
        dice: Dice,
        message: str | None = None,
    ) -> CommandResult:
        """Refuses a command whose requirement does not hold.

        Design: an attempt that addresses someone still happened, so a
        seller asked to sell at an unknown price can answer. It records one
        `command.refused` event and queues the addressee's reaction, in a
        bookkeeping transaction; no entity or module data changes
        (ADR 0026 amendment, ADR 0037).

        Args:
            state: The state before; never changed.
            command: The command's name.
            args: Its arguments besides the actor.
            actor: Who attempted it.
            addressed: Who the attempt addressed, if anyone.
            unmet: The requirement that failed.
            dice: Unused by bookkeeping, but every transaction has dice.
            message: The player message being handled, if any.

        Returns:
            The refusal; if it addressed another character, with the state
            and events of its `command.refused` and any queued reaction.
        """
        refused = self._refuse(state, unmet.reason, unmet.message)
        if not _addresses_someone(state, actor, addressed):
            return refused
        tx = CommandTransaction(
            state,
            dice,
            self.versions,
            actor=actor,
            is_command=False,
            message=message,
        )
        ctx = EffectContext.within(tx.context, self.ruleset, self._procedures)
        ctx.record(
            COMMAND_REFUSED,
            {
                "command": command,
                "actor": actor,
                "reason": unmet.reason,
                "addressee": addressed,
            },
        )
        cause = Cause(command=command, args=dict(args), refusal=unmet.reason)
        queue_reactions(ctx, fired(state, actor, addressed, [], cause))
        committed = tx.commit()
        return CommandResult(
            state=committed.state,
            events=committed.events,
            refusal=refused.refusal,
            turn=self.whose_turn(committed.state),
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
        addressed: str | None,
        tree: Node,
        dice: Dice,
        decided_by: str | None,
        message: str | None = None,
    ) -> CommandResult:
        actor = args[ACTOR]
        tx = CommandTransaction(
            state, dice, self.versions, actor=actor, message=message
        )
        ctx = EffectContext.within(tx.context, self.ruleset, self._procedures)
        turns = ensure_turns(ctx)
        if turns is not None and turns.mode != COMBAT:
            # Design: out of combat a move stops where combat would start;
            # effects ask, procedures answer (ADR 0007, ADR 0029).
            ctx.stop_moving = stop_where_combat_starts(self.ruleset)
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
            # Design: modules react to what the command changed, in its
            # transaction, so their changes commit or roll back with it
            # (ADR 0005, ADR 0038).
            run_after_command(ctx)
        except TreeRefused as refused:
            original = tx.rollback()
            return CommandResult(
                state=original,
                refusal=refused.refusal,
                turn=self.whose_turn(original),
            )
        # Design: triggers are checked after each command, before its
        # turn can end, so reaction turns follow it (ADR 0032, ADR 0033).
        cause = Cause(
            command=command.name,
            args={k: v for k, v in args.items() if k != ACTOR},
        )
        reactions = fired(
            ctx.state, actor, addressed, list(ctx.events), cause
        )
        queue_reactions(ctx, reactions)
        self._spend(ctx, command, actor)
        apply_mode_rules(
            ctx, actor, list(ctx.events), joiners=joiners(reactions)
        )
        resolutions = resolutions_in(ctx)
        committed = tx.commit()
        return CommandResult(
            state=committed.state,
            events=committed.events,
            resolutions=resolutions,
            turn=self.whose_turn(committed.state),
        )

    def _spend(
        self, ctx: EffectContext, command: CommandFile, actor: str
    ) -> None:
        """Pays for a command from the turn's budget; ends a spent turn."""
        turns = ctx.state.turn_order
        if turns is None or turns.current != actor:
            return
        used = turns.used
        if used is not None:
            # Design: movement is spent in feet as the moves record them;
            # a dash adds the actor's movement again (ADR 0024).
            mode = self.ruleset.modes[turns.mode]
            granted = 0
            if command.grants_move and mode.budget != NO_BUDGET:
                rule = MOVEMENT_RULES.get(mode.budget.movement)
                granted = rule(ctx.state.get(actor), self.ruleset)
            used = used.spend(
                command.cost, feet=spent_by(ctx.events, actor), granted=granted
            )
            ctx.state.turn_order = turns.model_copy(update={"used": used})
        if command.ends_turn or (used is not None and used.done):
            end_turn(ctx)

    def end_turn(
        self, state: GameState, dice: Dice, *, message: str | None = None
    ) -> CommandResult:
        """Ends the current turn: the next character in order goes.

        A new round begins when the order wraps; mode changes and joining
        (ADR 0024) are applied here too (ADR 0032). Scripted reaction
        turns that follow are played as well (ADR 0033).

        Args:
            state: The state before; never changed.
            dice: The dice, for initiative when someone joins.
            message: The player message being handled, stamped on every
                event (ADR 0040).

        Returns:
            The new state and its events.
        """
        ended = self._end_turn(state, dice, message=message)
        return self._play_scripted(ended, dice, message)

    def _play_scripted(
        self, result: CommandResult, dice: Dice, message: str | None = None
    ) -> CommandResult:
        """Plays every scripted reaction turn that is now due (ADR 0033).

        Design: a scripted reaction needs no controller, so the engine
        runs its command and ends its turn; only `agent` reactions wait
        for the pipeline to ask a controller.
        """
        while True:
            turns = result.state.turn_order
            due = turns.reacting if turns is not None else None
            if due is None or due.response in (AGENT, JOIN_COMBAT):
                return result
            command = self.ruleset.commands.get(due.response)
            takes_target = command is not None and (
                TARGET in command.command.params
            )
            decided_by = f"{REACTS_TO}.{due.trigger}"
            ran = self._execute(
                result.state,
                due.character,
                due.response,
                {TARGET: due.source} if takes_target else {},
                dice,
                decided_by=decided_by,
                message=message,
            ).model_copy(update={"decided_by": decided_by})
            result = _merged(result, ran, reaction=ran)
            after = result.state.turn_order
            if after is not None and after.reacting == due:
                ended = self._end_turn(
                    result.state, dice, refused=ran.refusal, message=message
                )
                result = _merged(result, ended)

    def _end_turn(
        self,
        state: GameState,
        dice: Dice,
        refused: Refusal | None = None,
        message: str | None = None,
    ) -> CommandResult:
        """`end_turn` without playing scripted reaction turns after it.

        Args:
            state: The state before.
            dice: The dice.
            refused: Why the scripted reaction this turn was for was
                refused, if it was; recorded before the turn ends.
            message: The player message being handled, if any.
        """
        turn = self.whose_turn(state)
        tx = CommandTransaction(
            state,
            dice,
            self.versions,
            actor=turn.actor if turn else None,
            is_command=False,
            message=message,
        )
        ctx = EffectContext.within(tx.context, self.ruleset, self._procedures)
        if ensure_turns(ctx) is not None and turn is not None:
            if refused is not None:
                # Design: a refused scripted reaction is logged, like a
                # refused behaviour choice (ADR 0025, ADR 0033).
                ctx.record(
                    REACTION_REFUSED,
                    {
                        "actor": turn.actor,
                        "reason": refused.reason,
                        "message": refused.message,
                    },
                )
            ctx.record(TURN_END, {"actor": turn.actor})
            end_turn(ctx)
            apply_mode_rules(ctx, turn.actor, [])
        committed = tx.commit()
        return CommandResult(
            state=committed.state,
            events=committed.events,
            turn=self.whose_turn(committed.state),
        )


def _merged(
    first: CommandResult,
    then: CommandResult,
    reaction: CommandResult | None = None,
) -> CommandResult:
    """Joins two engine calls made one after the other into one result.

    Args:
        first: The earlier call's result.
        then: The later call's result.
        reaction: A scripted reaction's own result, kept as it is.

    Returns:
        One result: the later state and turn, both calls' events.
    """
    kept = [*first.reactions, *([reaction] if reaction else [])]
    return CommandResult(
        reactions=kept,
        state=then.state,
        events=[*first.events, *then.events],
        resolutions=[*first.resolutions, *then.resolutions],
        refusal=first.refusal,
        turn=then.turn,
        decided_by=first.decided_by,
    )


def _addresses_someone(
    state: GameState, actor: str, addressed: str | None
) -> bool:
    """Whether an attempt spoke to another character in the state."""
    if addressed is None or addressed == actor:
        return False
    found = state.entities.get(addressed)
    return found is not None and found.type == EntityType.CHARACTER


def on_menu(actor: Entity, command: str) -> bool:
    """Whether a character may use a command (ADR 0033).

    Args:
        actor: Who acts.
        command: The command's name.

    Returns:
        True for a player character, or a command on a GM character's
        menu. A GM character without a menu may use nothing: an unlimited
        GM character is never the default.
    """
    if actor.controller == Controller.PLAYER:
        return True
    return actor.menu is not None and command in actor.menu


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
