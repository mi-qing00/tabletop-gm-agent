"""Knowledge's procedures: `inspect` and `read` (ADR 0037).

Each settles what a look or a read turns up and hands back one `reveal`
leaf per fact found, so every reveal is its own event. Registered by the
module's manifest, not on import (ADR 0038).
"""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.entity import Entity
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.resolution import (
    Resolution,
    Total,
    Verdict,
    Working,
    WorkingLine,
)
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
    """One d20 against every hidden `inspect` fact of the target.

    Design: one roll settles one look. Each hidden fact is checked with
    its own skill and difficulty, so the roll reveals every fact it beats
    and nothing else; a retry rolls again (ADR 0037).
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
            A success that reveals each fact the roll beats, a failure if
            it beats none or nothing is left to find, or `unknown_target`.

        Raises:
            ValueError: If the ruleset has no `inspect` difficulty formula.
        """
        actor = lookup(ctx, params.actor)
        if isinstance(actor, Refusal):
            return actor
        target = lookup(ctx, params.target)
        if isinstance(target, Refusal):
            return target
        hidden = [
            (ref, rule.reveal.inspect)
            for ref, rule in _rules(target)
            if isinstance(rule.reveal, InspectRule)
            and not knows_rule(actor.id, target.id, rule)
        ]
        base = Resolution(
            procedure=self.name,
            actor=actor.id,
            target=target.id,
            verdict=Verdict.FAILURE,
        )
        if not hidden:
            # Design: nothing is rolled and nothing found, as for a look
            # that misses; no refusal says nothing is left (ADR 0037).
            return Resolved(resolution=base)
        formulas = ctx.ruleset.difficulty
        if formulas is None or formulas.inspect is None:
            raise ValueError(
                f"ruleset '{ctx.ruleset.id}' has no inspect difficulty"
            )
        natural = ctx.dice.d20()
        found: list[str] = []
        workings: list[Working] = []
        for ref, inspect in hidden:
            bindings = Bindings(
                actor=actor,
                target=target,
                inputs={DIFFICULTY: inspect.difficulty},
            )
            difficulty = evaluate(
                formulas.inspect, bindings, ctx.ruleset, ctx.translator
            )
            bonus = evaluate(
                [
                    SkillBonus(
                        skill_bonus=SkillBonusBody(
                            of="actor", skill=inspect.skill
                        )
                    )
                ],
                bindings,
                ctx.ruleset,
                ctx.translator,
            )
            roll = Total.of(
                WorkingLine(term="d20", value=natural), *bonus.working
            )
            workings.append(Working(roll=roll, difficulty=difficulty))
            verdict, _ = d20_verdict(natural, roll.value, difficulty.value)
            if verdict == Verdict.SUCCESS:
                found.append(ref)
        # The working shown is the first hidden fact's, in authored order.
        shown = workings[0]
        verdict, critical = d20_verdict(
            natural, shown.roll.value, shown.difficulty.value
        )
        return Resolved(
            resolution=base.model_copy(
                update={
                    "verdict": Verdict.SUCCESS if found else Verdict.FAILURE,
                    "critical": critical,
                    "rolls": (natural,),
                    "working": shown,
                    "margin": ctx.translator.to_label(
                        MARGIN, shown.roll.value - shown.difficulty.value
                    ),
                }
            ),
            then=_reveals(found, actor.id),
        )


class ReadParams(BaseModel):
    """Parameters of `read`.

    Attributes:
        actor: Who reads.
        item: What is read, e.g. a note.
    """

    model_config = ConfigDict(extra="forbid")

    actor: EntityRef
    item: EntityRef


class Read(Procedure[ReadParams]):
    """Reveals the `read` facts of an item that the reader does not know.

    Design: nothing is rolled; reading again finds nothing new, which is
    a failure with no reveals (ADR 0037).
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
            is none, or `unknown_target`.
        """
        actor = lookup(ctx, params.actor)
        if isinstance(actor, Refusal):
            return actor
        item = lookup(ctx, params.item)
        if isinstance(item, Refusal):
            return item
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
