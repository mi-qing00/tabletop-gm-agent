from typing import Literal

import pytest
from pydantic import BaseModel, ConfigDict

from tabletop_gm.agents.base import Agent
from tabletop_gm.agents.blocks import BlockRenderer
from tabletop_gm.agents.prompt import PromptConfig
from tabletop_gm.core.registry import Registry


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    command: Literal["talk", "attack"]
    target: str


class Chooser(Agent[Choice]):
    """A test role: picks a command against someone in the scene."""

    role = "chooser"
    schema = Choice

    def validate(self, output, view):
        if output.target not in view["present"]:
            return f"{output.target} is not here"
        return None


@pytest.fixture
def blocks() -> Registry[BlockRenderer]:
    """A test-local registry, so the shared one is untouched."""
    local: Registry[BlockRenderer] = Registry("prompt block")

    @local.register("scene")
    def scene(view, options):
        return "Present: " + ", ".join(view["present"])

    @local.register("precedents")
    def precedents(view, options):
        limit = options.get("limit", 1)
        return "Precedents: " + "; ".join(view["precedents"][:limit])

    return local


@pytest.fixture
def config() -> PromptConfig:
    return PromptConfig.model_validate(
        {
            "template": "Choose.\n{{scene}}\n{{precedents}}\nReply in JSON.",
            "blocks": {
                "scene": {},
                "precedents": {"enabled": True, "options": {"limit": 1}},
            },
            "budget_chars": 500,
        }
    )


@pytest.fixture
def view() -> dict:
    return {"present": ["npc.odo"], "precedents": ["bribes work", "no"]}
