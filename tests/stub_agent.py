"""A stand-in for the `gm_agent` controller until M3 (ADR 0033)."""

from collections.abc import Mapping

from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.core.state import GameState
from tabletop_gm.pipeline.controllers import (
    GM_AGENT,
    Controller,
    behaviour_controllers,
)
from tabletop_gm.ruleset.content import Ruleset


class StubAgent:
    """Answers for a `gm_agent` character by choosing nothing."""

    decided_by = GM_AGENT

    def choose(self, state: GameState, actor: str) -> CommandChoice | None:
        """Ends the turn at once.

        Args:
            state: Unused.
            actor: Unused.

        Returns:
            None.
        """
        del state, actor
        return None


def gm_controllers(
    state: GameState, ruleset: Ruleset
) -> Mapping[str, Controller]:
    """Returns a controller for every GM character: behaviours and stubs.

    Args:
        state: The state.
        ruleset: Passed to the behaviours.

    Returns:
        Controllers by character id.
    """
    stubs = {
        e.id: StubAgent()
        for e in state.entities.values()
        if e.controller == GM_AGENT
    }
    return {**behaviour_controllers(state, ruleset), **stubs}
