"""Initiative: the order combatants act in (ADR 0024)."""

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.context import CommandContext
from tabletop_gm.core.resolution import Total, WorkingLine
from tabletop_gm.ruleset.modes import ORDERS, Ordered
from tabletop_gm.ruleset.stats import ability_mod

INITIATIVE = "initiative"
"""The type of event that records the initiative rolls."""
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


def roll_initiative(
    ctx: CommandContext, combatants: list[str]
) -> list[InitiativeRoll]:
    """Rolls initiative and records it as an event.

    Args:
        ctx: The command context; supplies the dice.
        combatants: Ids of everyone in the fight, rolled in sorted order so
            the same seed gives the same rolls.

    Returns:
        The rolls in turn order: highest total first, ties broken by the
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
    rolls.sort(key=turn_key)
    order = [r.entity for r in rolls]
    ctx.record(
        INITIATIVE,
        {
            "order": order,
            "rolls": [r.model_dump(mode="json") for r in rolls],
        },
        rolls=[r.total.working[0].value for r in rolls],
    )
    return rolls


def turn_key(roll: InitiativeRoll) -> tuple[int, int, str]:
    """Sorts initiative rolls into turn order (ADR 0024).

    Args:
        roll: One combatant's roll.

    Returns:
        A key putting the highest total first, then the higher dexterity
        score, then the lower id.
    """
    return (-roll.total.value, -roll.dex, roll.entity)


@ORDERS.register("initiative")
def initiative(ctx: CommandContext, participants: list[str]) -> Ordered:
    """Rolls initiative for everyone taking part (ADR 0024).

    Args:
        ctx: The command context; supplies the dice and records the rolls.
        participants: Everyone taking part.

    Returns:
        The participants in initiative order, with their totals.
    """
    rolls = roll_initiative(ctx, participants)
    return Ordered(
        order=[r.entity for r in rolls],
        initiative={r.entity: r.total.value for r in rolls},
    )
