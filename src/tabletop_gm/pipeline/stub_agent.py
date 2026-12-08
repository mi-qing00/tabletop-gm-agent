"""A stand-in for the `gm_agent` controller until the roleplay agent (T15).

Design: it reaches knowledge through the perspective provider, as every
caller outside the knowledge module must (ADR 0040).
"""

from collections.abc import Mapping

from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.briefing.sources import perspective_of
from tabletop_gm.core.entity import Trigger
from tabletop_gm.core.state import GameState
from tabletop_gm.pipeline.controllers import (
    GM_AGENT,
    Controller,
    behaviour_controllers,
)
from tabletop_gm.ruleset.content import Ruleset
from tabletop_gm.ruleset.translate import Translator

TELL = "tell"
PRICE = "price"


class StubAgent:
    """Answers for a `gm_agent` character as a seller would, or not at all.

    Addressed on a reaction turn, it tells whoever addressed it the price
    of the first item it holds whose price that one does not know, if it
    may `tell`; otherwise it chooses nothing.

    Attributes:
        decided_by: Recorded on its commands.
        translator: Its ruleset's labels, for the perspective queries.
    """

    decided_by = GM_AGENT

    def __init__(self, ruleset: Ruleset) -> None:
        """Creates the stand-in.

        Args:
            ruleset: The ruleset in play.
        """
        self.translator = Translator(ruleset)

    def choose(self, state: GameState, actor: str) -> CommandChoice | None:
        """Tells an asker a price it lacks, else ends the turn.

        Args:
            state: The state.
            actor: The GM character whose turn it is.

        Returns:
            A `tell`, or None.
        """
        turns = state.turn_order
        reacting = turns.reacting if turns is not None else None
        seller = state.get(actor)
        if (
            reacting is None
            or reacting.trigger != Trigger.ADDRESSED
            or seller.menu is None
            or TELL not in seller.menu
        ):
            return None
        asker = reacting.source
        mine = perspective_of(state, actor, self.translator).refs()
        theirs = perspective_of(state, asker, self.translator).refs()
        for item in seller.inventory:
            price = f"{item}.{PRICE}"
            if price in mine and price not in theirs:
                return CommandChoice(
                    command=TELL, args={"to": asker, "fact": price}
                )
        return None


def gm_controllers(
    state: GameState, ruleset: Ruleset
) -> Mapping[str, Controller]:
    """Returns a controller for every GM character: behaviours and stubs.

    Args:
        state: The state.
        ruleset: Passed to the behaviours and the stubs.

    Returns:
        Controllers by character id.
    """
    stubs = {
        e.id: StubAgent(ruleset)
        for e in state.entities.values()
        if e.controller == GM_AGENT
    }
    return {**behaviour_controllers(state, ruleset), **stubs}
