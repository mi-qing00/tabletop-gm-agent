"""Knowledge: facts, reveal rules and who knows what (ADR 0037).

The module owns its data (ADR 0038 amendment): `facts` and `disclose` on
entities, and the world's standalone facts in the game state.
"""

from tabletop_gm.core.requirements import register_requirement
from tabletop_gm.effects.base import effect
from tabletop_gm.effects.hooks import AFTER_COMMAND, Hook
from tabletop_gm.modules.knowledge.effects import AssignHandle, Reveal
from tabletop_gm.modules.knowledge.lint import (
    check_disclosed_attributes,
    check_fact_ids,
    check_inspect_rules,
    check_known_by,
)
from tabletop_gm.modules.knowledge.load import load_state
from tabletop_gm.modules.knowledge.model import (
    NAME,
    KnowledgeFields,
    KnowledgeState,
)
from tabletop_gm.modules.knowledge.procedures import (
    INSPECT,
    INSPECT_SKILL,
    READ_PROCEDURE,
    Inspect,
    InspectSkill,
    Read,
)
from tabletop_gm.modules.knowledge.queries import KnowledgePerspective
from tabletop_gm.modules.knowledge.requirements import KNOWS, Knows
from tabletop_gm.modules.knowledge.sight import (
    ASSIGN_HANDLE,
    REVEAL,
    reveal_sight,
)
from tabletop_gm.procedures.base import procedure
from tabletop_gm.ruleset.lint_registry import LINT_RULES, module_rule
from tabletop_gm.ruleset.manifest import Module
from tabletop_gm.ruleset.perspective import register_perspective

LINT = {
    "knowledge_fact_ids": check_fact_ids,
    "knowledge_known_by": check_known_by,
    "knowledge_disclosed_attributes": check_disclosed_attributes,
    "knowledge_inspect_rules": check_inspect_rules,
}
"""Knowledge's lint rules, by registered name."""


SIGHT_HOOK = "knowledge.sight"
"""The after_command hook that reveals what characters see."""


def register() -> None:
    """Adds knowledge's effects, procedures, requirement, hook and lints.

    Also registers its queries as the perspective provider (ADR 0040).
    """
    effect(REVEAL)(Reveal)
    effect(ASSIGN_HANDLE)(AssignHandle)
    procedure(INSPECT, delegates=True)(Inspect)
    procedure(INSPECT_SKILL)(InspectSkill)
    procedure(READ_PROCEDURE)(Read)
    register_requirement(KNOWS, Knows())
    AFTER_COMMAND.add(SIGHT_HOOK, Hook(module=NAME, run=reveal_sight))
    for name, rule in LINT.items():
        LINT_RULES.add(name, module_rule(NAME, rule))
    register_perspective(NAME, KnowledgePerspective())


MODULE = Module(
    name=NAME,
    register=register,
    entity_fields=KnowledgeFields,
    state=KnowledgeState,
    load_state=load_state,
)
