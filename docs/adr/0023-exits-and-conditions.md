# 0023. Exits are objects with conditions; conditions are shared

- Status: accepted
- Date: 2026-12-05
- Supersedes: the "exits are relations" part of ADR 0011

## Context

Exits were `exit_*` relations. A closed gate, a locked door or a passage that needs a key could
not be expressed. NPC facts, actions and policies will need the same kind of check later.

## Decision

Locations have an `exits` field: a mapping from a direction to an `Exit`:

```yaml
exits:
  west: {to: loc.square}
  east:
    to: loc.cave
    requires: {attribute: {entity: feat.gate, name: open, equals: true}}
    blocked_by: feat.gate
```

`requires` is a **condition**, defined once in `core/conditions.py` and used everywhere:

- `attribute: {entity, name, equals}`: an entity's attribute has a value.
- `actor_has: {item}`: the actor carries an item.
- `has_tag: {entity, tag}`: an entity carries a tag.
- `actor_is: {entity}`: only this entity qualifies.
- `all: [...]`, `any: [...]`, `not: ...`: combinations.

`actor` means whoever is acting. Evaluating a condition returns whether it holds and, when it
does not, which part failed. A move through an exit whose condition fails is refused with
`exit_blocked`, naming the failed part and `blocked_by` if given. The linter checks every entity,
attribute, tag and item a condition names.

## Consequences

- Gates, keys and one-person passages need content only.
- M4's NPC facts can reuse the same conditions (`when:`), as can actions and policies.
