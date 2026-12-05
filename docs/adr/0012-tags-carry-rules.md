# 0012. Tags carry rules; the attitude scale

- Status: accepted
- Date: 2026-12-05

## Context

In the skeleton, Odo had both the `protected` tag and `policies: {hostile: forbid}`: the same
fact twice. Tag definitions held only a description, so tags had no effect on the rules.

## Decision

A tag's definition in `tags.yaml` can carry rules:

- `description`: shown to agents.
- `grants_policy`: read by the validator (`protected` grants `hostile: forbid`).
- `check_modifier`: a circumstance label applied by procedures (`charmed` makes persuasion
  against its source `favourable`).

Policy precedence: core invariant, the entity's own `policies`, policies granted by its tags,
world default, ruleset default.

Attitude is an attribute on the scale `hostile`, `wary`, `neutral`, `friendly`, `charmed`.
`shift_attitude` moves one step per success; the difficulty formula reads it.

## Consequences

- Each fact is stated once. Most protected characters need only the tag.
- Tag meanings are rebalanced in YAML; modifiers stay labels, so prompts never see numbers.
