from tabletop_gm.core.dice import Dice
from tabletop_gm.procedures.initiative import INITIATIVE, roll_initiative
from tests.unit.effects.helpers import entity, make_state
from tests.unit.procedures.helpers import context


def state():
    return make_state(
        entity("pc.hero", attributes={"dex": 14}),  # +2
        entity("npc.goblin", attributes={"dex": 15}),  # +2
        entity("npc.bat", attributes={"dex": 15}),  # +2
        entity("npc.ogre", attributes={"dex": 8}),  # -1
    )


COMBATANTS = ["pc.hero", "npc.goblin", "npc.bat", "npc.ogre"]


def test_the_same_seed_gives_the_same_order():
    orders = {
        tuple(
            r.entity
            for r in roll_initiative(context(state(), Dice(seed=7)), COMBATANTS)
        )
        for _ in range(3)
    }

    assert len(orders) == 1


def test_ties_go_to_the_higher_dexterity_then_the_id():
    # Rolled in id order: bat, goblin, ogre, hero; every total is 12.
    ctx = context(state(), Dice(replay=[10, 10, 13, 10]))

    order = [r.entity for r in roll_initiative(ctx, COMBATANTS)]

    assert order == ["npc.bat", "npc.goblin", "pc.hero", "npc.ogre"]


def test_initiative_is_recorded_with_its_rolls():
    ctx = context(state(), Dice(replay=[10, 10, 13, 10]))

    roll_initiative(ctx, COMBATANTS)

    [event] = ctx.events
    assert event.type == INITIATIVE
    assert sorted(event.rolls) == [10, 10, 10, 13]
