"""`attack`: d20 + ability + proficiency against armour; damage on a hit.

The target must be within the weapon's reach, or its range for a ranged
weapon, and visible; cover adds to its armour (ADR 0029).
"""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.entity import DEFEATED, Entity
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
from tabletop_gm.core.state import DifferentLocations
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
from tabletop_gm.ruleset.stats import (
    ability_mod,
    reach,
    weapon_range,
    wielded,
)
from tabletop_gm.ruleset.translate import BLOW, COVER, MARGIN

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
    # Design: finesse and ranged weapons use dexterity, others strength
    # (ADR 0021, ADR 0029).
    if weapon is None:
        return STRENGTH
    if weapon.attributes.get("finesse") is True:
        return DEXTERITY
    return DEXTERITY if weapon_range(weapon) is not None else STRENGTH


def _too_far(
    ctx: EffectContext, actor: Entity, target: Entity, weapon: Entity | None
) -> Refusal | None:
    """Refuses a target beyond the weapon's reach or range."""
    shoots = weapon_range(weapon)
    try:
        feet = distance_between(ctx.state, actor.id, target.id)
    except DifferentLocations:
        return Refusal(
            reason="different_location", message=f"{target.name} is not here"
        )
    except NoPosition:
        feet = None
    if shoots is not None:
        if feet is None or feet > shoots:
            return Refusal(
                reason="out_of_range",
                message=f"{target.name} is beyond the range of "
                f"{actor.name}'s weapon",
                details={"range": shoots},
            )
        return None
    reaches = reach(weapon, ctx.ruleset)
    if feet is None or feet > reaches:
        return Refusal(
            reason="out_of_reach",
            message=f"{target.name} is out of {actor.name}'s reach",
            details={"reach": reaches},
        )
    return None


@procedure("attack", categories=frozenset({"harmful"}))
class Attack(Procedure[AttackParams]):
    """A weapon or unarmed attack against a target in reach and sight."""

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
            refusal: `unknown_target`, `target_defeated`,
            `different_location`, `out_of_reach`, `out_of_range` or
            `not_visible`.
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
        weapon = wielded(ctx.state, actor)
        too_far = _too_far(ctx, actor, target, weapon)
        if too_far is not None:
            return too_far
        sight = sees(ctx.state, actor.id, target.id)
        if not sight.visible:
            return Refusal(
                reason="not_visible",
                message=f"{actor.name} cannot see {target.name}",
            )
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
        # Design: cover's number comes from the ruleset's cover set and
        # adds to the target's armour (ADR 0001, ADR 0029).
        covered = ctx.translator.modifier(COVER, sight.cover)
        if covered:
            armour = armour.plus(
                WorkingLine(term=f"{sight.cover} cover", value=covered)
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
            cover=sight.cover,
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
