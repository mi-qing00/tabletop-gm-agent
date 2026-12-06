"""`check`: d20 + skill bonus against a difficulty from difficulty.yaml."""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.dice import D20_SIDES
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
from tabletop_gm.procedures.base import NATURAL_1, Procedure, procedure
from tabletop_gm.ruleset.content import CIRCUMSTANCE
from tabletop_gm.ruleset.formula import (
    Bindings,
    SkillBonus,
    SkillBonusBody,
    evaluate,
)
from tabletop_gm.ruleset.translate import MARGIN

STANDARD = "standard"
"""The circumstance when nothing notable helps or hinders."""


class CheckParams(BaseModel):
    """Parameters of `check`.

    Attributes:
        actor: Who rolls.
        skill: The skill rolled, from skills.yaml.
        target: Who resists, for an opposed check; None for an unopposed
            one.
        circumstance: A circumstance label (ADR 0001).
    """

    model_config = ConfigDict(extra="forbid")

    actor: EntityRef
    skill: str
    target: EntityRef | None = None
    circumstance: str = STANDARD


def d20_verdict(
    natural: int, total: int, difficulty: int
) -> tuple[Verdict, bool]:
    """Decides a d20 roll: naturals first, then the totals.

    Args:
        natural: The face the d20 showed.
        total: The roll plus modifiers.
        difficulty: The number to meet.

    Returns:
        The verdict and whether it was critical. A natural 20 always
        succeeds critically and a natural 1 always fails critically
        (ADR 0008).
    """
    if natural == D20_SIDES:
        return Verdict.SUCCESS, True
    if natural == NATURAL_1:
        return Verdict.FAILURE, True
    return (Verdict.SUCCESS if total >= difficulty else Verdict.FAILURE), False


@procedure("check")
class Check(Procedure[CheckParams]):
    """A skill check, opposed by a target or against the situation."""

    Params = CheckParams

    def resolve(
        self, ctx: EffectContext, params: CheckParams
    ) -> Resolved | Refusal:
        """Rolls the check.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            The resolution with its working and margin label, or a refusal:
            `unknown_target`, `unknown_skill` or `unknown_label`.

        Raises:
            ValueError: If the ruleset has no difficulty.yaml.
        """
        actor = lookup(ctx, params.actor)
        if isinstance(actor, Refusal):
            return actor
        target = None
        if params.target is not None:
            target = lookup(ctx, params.target)
            if isinstance(target, Refusal):
                return target
        skill = ctx.ruleset.skills.get(params.skill)
        if skill is None:
            return Refusal(
                reason="unknown_skill",
                message=f"there is no skill '{params.skill}'",
            )
        if params.circumstance not in ctx.ruleset.label_set(CIRCUMSTANCE):
            return Refusal(
                reason="unknown_label",
                message=f"'{params.circumstance}' is not a {CIRCUMSTANCE}",
            )
        formulas = ctx.ruleset.difficulty
        if formulas is None:
            raise ValueError(
                f"ruleset '{ctx.ruleset.id}' has no difficulty.yaml"
            )
        bindings = Bindings(
            actor=actor,
            target=target,
            inputs={
                CIRCUMSTANCE: params.circumstance,
                "opposed_by": skill.opposed_by,
            },
        )
        formula = formulas.opposed if target is not None else formulas.unopposed
        difficulty = evaluate(formula, bindings, ctx.ruleset, ctx.translator)
        bonus = evaluate(
            [
                SkillBonus(
                    skill_bonus=SkillBonusBody(of="actor", skill=params.skill)
                )
            ],
            bindings,
            ctx.ruleset,
            ctx.translator,
        )
        natural = ctx.dice.d20()
        roll = Total.of(WorkingLine(term="d20", value=natural), *bonus.working)
        verdict, critical = d20_verdict(natural, roll.value, difficulty.value)
        return Resolved(
            resolution=Resolution(
                procedure=self.name,
                actor=actor.id,
                target=params.target,
                verdict=verdict,
                critical=critical,
                rolls=(natural,),
                working=Working(roll=roll, difficulty=difficulty),
                margin=ctx.translator.to_label(
                    MARGIN, roll.value - difficulty.value
                ),
            )
        )
