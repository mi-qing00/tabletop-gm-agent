"""Which policy applies to an entity.

Design: precedence is the entity's own policies, then policies granted by its
tags, then the world default, then allow (ADR 0012). Core invariants are
checked before policies and are not handled here.
"""

from tabletop_gm.core.entity import Entity, PolicyValue
from tabletop_gm.ruleset.content import Ruleset, World

DEFAULT_POLICY: PolicyValue = "allow"
"""What applies when nothing sets a policy."""

# Most restrictive first: when two tags disagree, the stricter one wins, so
# adding a tag can never quietly lift another tag's protection.
_STRICTNESS: tuple[PolicyValue, ...] = (
    "forbid",
    "allow_with_consequences",
    "allow",
)


def policy_for(
    entity: Entity, policy: str, ruleset: Ruleset, world: World
) -> PolicyValue:
    """Returns the value of a policy for an entity.

    Args:
        entity: The entity acted on.
        policy: The policy name, e.g. "hostile".
        ruleset: Supplies tag definitions.
        world: Supplies the world default policies.

    Returns:
        "forbid", "allow" or "allow_with_consequences".
    """
    if policy in entity.policies:
        return entity.policies[policy]
    granted = _granted_by_tags(entity, policy, ruleset)
    if granted is not None:
        return granted
    return world.policies.get(policy, DEFAULT_POLICY)


def _granted_by_tags(
    entity: Entity, policy: str, ruleset: Ruleset
) -> PolicyValue | None:
    values = {
        ruleset.tags[tag.name].grants_policy[policy]
        for tag in entity.tags
        if tag.name in ruleset.tags
        and policy in ruleset.tags[tag.name].grants_policy
    }
    for value in _STRICTNESS:
        if value in values:
            return value
    return None
