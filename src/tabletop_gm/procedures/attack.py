"""`attack`: d20 + ability + proficiency against armour; damage on a hit."""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.entity import DEFEATED, WIELDING, Entity
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.core.resolution import (
    Resolution,
    Total,
    Verdict,
    Working,
    WorkingLine,
)
from tabletop_gm.core.state import Band, DifferentLocations
from tabletop_gm.effects.base import Refusal, lookup
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.damage import HP
from tabletop_gm.effects.resolution import Resolved
from tabletop_gm.effects.set_attribute import MAX_HP
from tabletop_gm.effects.tree import Leaf
from tabletop_gm.procedures.base import Procedure, procedure
from tabletop_gm.procedures.check import d20_verdict
from tabletop_gm.ruleset.formula import (
    AbilityMod,
    AbilityModBody,
    Bindings,
    Proficiency,
    ProficiencyBody,
    evaluate,
)
from tabletop_gm.ruleset.stats import ability_mod
from tabletop_gm.ruleset.translate import BLOW, MARGIN

AC = "ac"
"""The attribute an attack roll must meet."""
STRENGTH = "str"
DEXTERITY = "dex"
UNARMED_BASE = 1
"""Unarmed damage is this plus the strength modifier (ADR 0021)."""


class AttackParams(BaseModel):
    """Parameters of `attack`.

    Attributes:
        actor: The attacker; fights with what it wields.
        target: Who is attacked.
    """

    model_config = ConfigDict(extra="forbid")

    actor: EntityRef
    target: EntityRef


def _weapon(ctx: EffectContext, actor: Entity) -> Entity | None:
    weapon_id = actor.relations.get(WIELDING)
    if weapon_id is None or weapon_id not in actor.inventory:
        return None
    return ctx.state.get(weapon_id)


def _damage(
    ctx: EffectContext, actor: Entity, weapon: Entity | None, critical: bool
) -> tuple[Total, tuple[int, ...]]:
    """Rolls damage: the weapon's dice plus the ability modifier."""
    if weapon is None:
        # Design: unarmed damage is 1 + strength modifier in total
        # (ADR 0021); there are no dice to double.
        raw = Total.of(
            WorkingLine(term="unarmed", value=UNARMED_BASE),
            WorkingLine(
                term=f"{STRENGTH} mod (actor)",
                value=ability_mod(actor, STRENGTH),
            ),
        )
        dice: tuple[int, ...] = ()
    else:
        notation = str(weapon.attributes["damage"])
        rolled = ctx.dice.roll_notation(notation, double_dice=critical)
        label = f"{notation} doubled" if critical else notation
        ability = _ability(weapon)
        lines = [
            WorkingLine(term=label, value=sum(rolled.dice) + rolled.modifier)
        ]
        lines.append(
            WorkingLine(
                term=f"{ability} mod (actor)", value=ability_mod(actor, ability)
            )
        )
        raw = Total.of(*lines)
        dice = rolled.dice
    if raw.value < 0:
        raw = raw.plus(WorkingLine(term="no less than 0", value=-raw.value))
    return raw, dice


def _ability(weapon: Entity | None) -> str:
    # Design: finesse weapons use dexterity, others strength (ADR 0021).
    if weapon is not None and weapon.attributes.get("finesse") is True:
        return DEXTERITY
    return STRENGTH


@procedure("attack", categories=frozenset({"harmful"}))
class Attack(Procedure[AttackParams]):
    """A weapon or unarmed attack against an engaged target."""

    Params = AttackParams

    def resolve(
        self, ctx: EffectContext, params: AttackParams
    ) -> Resolved | Refusal:
        """Rolls to hit and, on a hit, adds a damage effect.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            The resolution with margin and, on a hit, blow labels; or a
            refusal: `unknown_target`, `target_defeated` or `not_engaged`.
        """
        actor = lookup(ctx, params.actor)
        if isinstance(actor, Refusal):
            return actor
        target = lookup(ctx, params.target)
        if isinstance(target, Refusal):
            return target
        if target.has_tag(DEFEATED):
            return Refusal(
                reason="target_defeated",
                message=f"{target.name} is already defeated",
            )
        try:
            band = ctx.state.band_between(actor.id, target.id)
        except DifferentLocations:
            band = None
        if band != Band.ENGAGED:
            return Refusal(
                reason="not_engaged",
                message=f"{actor.name} is not close enough to {target.name}",
            )
        weapon = _weapon(ctx, actor)
        ability = _ability(weapon)
        bonus = evaluate(
            [
                AbilityMod(
                    ability_mod=AbilityModBody(of="actor", ability=ability)
                ),
                Proficiency(proficiency=ProficiencyBody(of="actor")),
            ],
            Bindings(actor=actor, target=target),
            ctx.ruleset,
            ctx.translator,
        )
        natural = ctx.dice.d20()
        roll = Total.of(WorkingLine(term="d20", value=natural), *bonus.working)
        armour = Total.of(
            WorkingLine(term=f"{AC} (target)", value=target.number(AC))
        )
        verdict, critical = d20_verdict(natural, roll.value, armour.value)
        resolution = Resolution(
            procedure=self.name,
            actor=actor.id,
            target=target.id,
            verdict=verdict,
            critical=critical,
            rolls=(natural,),
            working=Working(roll=roll, difficulty=armour),
            margin=ctx.translator.to_label(MARGIN, roll.value - armour.value),
        )
        if verdict == Verdict.FAILURE:
            return Resolved(resolution=resolution)
        damage, dice = _damage(ctx, actor, weapon, critical)
        hurt = Leaf(
            effect="damage",
            params={"target": target.id, "amount": damage.value},
        )
        blow = ctx.translator.to_label(
            BLOW, damage.value, of=target.number(MAX_HP, target.number(HP))
        )
        resolution = resolution.model_copy(
            update={
                "rolls": (natural, *dice),
                "working": Working(roll=roll, difficulty=armour, damage=damage),
                "blow": blow,
            }
        )
        return Resolved(resolution=resolution, then=(hurt,))
