"""Initiative: the order combatants act in (ADR 0024)."""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.outcome import Total, WorkingLine
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.ruleset.stats import ability_mod

INITIATIVE = "initiative"
"""The kind of event that records the initiative rolls."""
DEXTERITY = "dex"
_AVERAGE_SCORE = 10


class InitiativeRoll(BaseModel):
    """One combatant's initiative.

    Attributes:
        entity: The combatant.
        total: d20 + dexterity modifier, with its working.
        dex: The dexterity score, the first tie-break.
    """

    model_config = ConfigDict(frozen=True)

    entity: str
    total: Total
    dex: int


def roll_initiative(ctx: EffectContext, combatants: list[str]) -> list[str]:
    """Rolls initiative and records it as an event.

    Args:
        ctx: The turn's context; supplies the dice.
        combatants: Ids of everyone in the fight, rolled in sorted order so
            the same seed gives the same rolls.

    Returns:
        The ids in turn order: highest total first, ties broken by the
        higher dexterity score, then by id (ADR 0024).
    """
    rolls: list[InitiativeRoll] = []
    for entity_id in sorted(combatants):
        entity = ctx.state.get(entity_id)
        total = Total.of(
            WorkingLine(term="d20", value=ctx.dice.d20()),
            WorkingLine(
                term=f"{DEXTERITY} mod", value=ability_mod(entity, DEXTERITY)
            ),
        )
        rolls.append(
            InitiativeRoll(
                entity=entity_id,
                total=total,
                dex=entity.number(DEXTERITY, _AVERAGE_SCORE),
            )
        )
    rolls.sort(key=lambda r: (-r.total.value, -r.dex, r.entity))
    order = [r.entity for r in rolls]
    event = ctx.record(
        INITIATIVE,
        {
            "order": order,
            "rolls": [r.model_dump(mode="json") for r in rolls],
        },
    )
    event.rolls = [r.total.working[0].value for r in rolls]
    return order
