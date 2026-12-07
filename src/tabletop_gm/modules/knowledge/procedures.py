"""Knowledge's procedures: `inspect` and `read` (ADR 0037).

Each settles what a look or a read turns up and hands back one `reveal`
leaf per fact found, so every reveal is its own event. Registered by the
module's manifest, not on import (ADR 0038).
"""

from pydantic import BaseModel, ConfigDict, PositiveInt

from tabletop_gm.core.entity import Entity
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.resolution import (
    Resolution,
    Total,
    Verdict,
    Working,
    WorkingLine,
)
from tabletop_gm.core.space.distance import NoPosition, distance_between
from tabletop_gm.core.space.sight import sees
from tabletop_gm.core.state import DifferentLocations, GameState
from tabletop_gm.effects.base import Refusal, lookup
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.resolution import Resolved
from tabletop_gm.effects.tree import Leaf
from tabletop_gm.modules.knowledge.model import (
    READ,
    InspectRule,
    KnowledgeRule,
    fact_ref,
    knowledge_of,
    knows_rule,
)
from tabletop_gm.modules.knowledge.model import (
    Inspect as InspectSpec,
)
from tabletop_gm.modules.knowledge.sight import REVEAL
from tabletop_gm.procedures.base import Procedure
from tabletop_gm.procedures.check import d20_verdict
from tabletop_gm.ruleset.formula import (
    Bindings,
    SkillBonus,
    SkillBonusBody,
    evaluate,
)
from tabletop_gm.ruleset.translate import MARGIN

INSPECT = "inspect"
"""The procedure behind the `inspect` command."""
READ_PROCEDURE = "read"
"""The procedure behind the `read` command."""
DIFFICULTY = "difficulty"
"""The input the `inspect` difficulty formula reads its label from."""
OUT_OF_REACH = "out_of_reach"
"""The refusal when the reader neither holds the item nor stands by it."""


def _rules(entity: Entity) -> list[tuple[str, KnowledgeRule]]:
    """An entity's facts, then its disclosed attributes, by reference."""
    fields = knowledge_of(entity)
    return [
        *((fact_ref(entity.id, f.id), f) for f in fields.facts),
        *((fact_ref(entity.id, a), d) for a, d in fields.disclose.items()),
    ]


def _reveals(refs: list[str], to: str) -> tuple[Leaf, ...]:
    return tuple(
        Leaf(effect=REVEAL, params={"ref": ref, "to": to}) for ref in refs
    )


class InspectParams(BaseModel):
    """Parameters of `inspect`.

    Attributes:
        actor: Who looks.
        target: What is looked at.
    """

    model_config = ConfigDict(extra="forbid")

    actor: EntityRef
    target: EntityRef


class Inspect(Procedure[InspectParams]):
    """One d20 per skill against the target's hidden `inspect` facts.

    Design: one look rolls once for each distinct skill among the hidden
    facts, in authored order; each roll reveals that skill's facts whose
    difficulty it beats. A retry rolls again (ADR 0037 amendment).
    """

    Params = InspectParams

    def resolve(
        self, ctx: EffectContext, params: InspectParams
    ) -> Resolved | Refusal:
        """Rolls the look.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A success that reveals each fact a roll beats; a failure if no
            roll beats any, or with no roll if nothing is left to find; or
            `unknown_target`. The working shown is the first skill's roll
            against its first fact.

        Raises:
            ValueError: If the ruleset has no `inspect` difficulty formula.
        """
        actor = lookup(ctx, params.actor)
        if isinstance(actor, Refusal):
            return actor
        target = lookup(ctx, params.target)
        if isinstance(target, Refusal):
            return target
        by_skill: dict[str, list[tuple[str, InspectSpec]]] = {}
        for ref, rule in _rules(target):
            if isinstance(rule.reveal, InspectRule) and not knows_rule(
                actor.id, target.id, rule
            ):
                inspect = rule.reveal.inspect
                by_skill.setdefault(inspect.skill, []).append((ref, inspect))
        base = Resolution(
            procedure=self.name,
            actor=actor.id,
            target=target.id,
            verdict=Verdict.FAILURE,
        )
        if not by_skill:
            # Design: nothing is rolled and nothing found, as for a look
            # that misses; no refusal says nothing is left (ADR 0037).
            return Resolved(resolution=base)
        rolls: list[int] = []
        found: list[str] = []
        workings: list[Working] = []
        for skill, facts in by_skill.items():
            natural = ctx.dice.d20()
            rolls.append(natural)
            for ref, working in self._look(
                ctx, actor, target, skill, natural, facts
            ):
                workings.append(working)
                verdict, _ = d20_verdict(
                    natural, working.roll.value, working.difficulty.value
                )
                if verdict == Verdict.SUCCESS:
                    found.append(ref)
        shown = workings[0]
        _, critical = d20_verdict(
            rolls[0], shown.roll.value, shown.difficulty.value
        )
        return Resolved(
            resolution=base.model_copy(
                update={
                    "verdict": Verdict.SUCCESS if found else Verdict.FAILURE,
                    "critical": critical,
                    "rolls": tuple(rolls),
                    "working": shown,
                    "margin": ctx.translator.to_label(
                        MARGIN, shown.roll.value - shown.difficulty.value
                    ),
                }
            ),
            then=_reveals(found, actor.id),
        )

    def _look(
        self,
        ctx: EffectContext,
        actor: Entity,
        target: Entity,
        skill: str,
        natural: int,
        facts: list[tuple[str, InspectSpec]],
    ) -> list[tuple[str, Working]]:
        """One skill's roll against each of its facts' difficulties."""
        formulas = ctx.ruleset.difficulty
        if formulas is None or formulas.inspect is None:
            raise ValueError(
                f"ruleset '{ctx.ruleset.id}' has no inspect difficulty"
            )
        bonus = evaluate(
            [SkillBonus(skill_bonus=SkillBonusBody(of="actor", skill=skill))],
            Bindings(actor=actor, target=target),
            ctx.ruleset,
            ctx.translator,
        )
        roll = Total.of(WorkingLine(term="d20", value=natural), *bonus.working)
        results: list[tuple[str, Working]] = []
        for ref, inspect in facts:
            bindings = Bindings(
                actor=actor,
                target=target,
                inputs={DIFFICULTY: inspect.difficulty},
            )
            difficulty = evaluate(
                formulas.inspect, bindings, ctx.ruleset, ctx.translator
            )
            results.append((ref, Working(roll=roll, difficulty=difficulty)))
        return results


class ReadParams(BaseModel):
    """Parameters of `read`.

    Attributes:
        actor: Who reads.
        item: What is read, e.g. a note.
        reach: How close, in feet, the reader must stand to an item it
            does not hold; content gives it (5 ft in `read.yaml`).
    """

    model_config = ConfigDict(extra="forbid")

    actor: EntityRef
    item: EntityRef
    reach: PositiveInt


def _within_reach(
    state: GameState, reader: Entity, item: Entity, reach: int
) -> bool:
    """Whether the reader holds the item, or sees it within reach."""
    if item.id in reader.inventory:
        return True
    try:
        close = distance_between(state, reader.id, item.id) <= reach
        return close and sees(state, reader.id, item.id).visible
    except (DifferentLocations, NoPosition):
        return False


class Read(Procedure[ReadParams]):
    """Reveals the `read` facts of an item that the reader does not know.

    Design: nothing is rolled; reading again finds nothing new, which is
    a failure with no reveals. The reader holds the item, or stands within
    reach of it and sees it (ADR 0037 amendment).
    """

    Params = ReadParams

    def resolve(
        self, ctx: EffectContext, params: ReadParams
    ) -> Resolved | Refusal:
        """Reads the item.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A success revealing each unknown `read` fact, a failure if there
            is none, or a refusal: `unknown_target` or `out_of_reach`.
        """
        actor = lookup(ctx, params.actor)
        if isinstance(actor, Refusal):
            return actor
        item = lookup(ctx, params.item)
        if isinstance(item, Refusal):
            return item
        if not _within_reach(ctx.state, actor, item, params.reach):
            return Refusal(
                reason=OUT_OF_REACH,
                message=f"{item.name} is not within {params.reach} ft",
            )
        found = [
            ref
            for ref, rule in _rules(item)
            if rule.reveal == READ and not knows_rule(actor.id, item.id, rule)
        ]
        return Resolved(
            resolution=Resolution(
                procedure=self.name,
                actor=actor.id,
                target=item.id,
                verdict=Verdict.SUCCESS if found else Verdict.FAILURE,
            ),
            then=_reveals(found, actor.id),
        )
