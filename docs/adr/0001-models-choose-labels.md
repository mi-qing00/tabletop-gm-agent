# 0001. Models choose labels; the engine computes numbers

- Status: accepted
- Date: 2026-12-03

## Context

Language models set numbers inconsistently: the same action gets DC 12 in one run and DC 20 in
the next. They are reliable at choosing between described categories.

## Decision

Every choice a model makes is a label from a list generated from the ruleset (a procedure, a
circumstance, a consequence type). Formulas in ruleset YAML turn labels and entity data into
numbers. The same layer turns engine numbers back into labels for the narrator and NPCs
("near_death", "barely_failed"). Exact numbers stay inside the engine, on the player's state card
and in the logs.

## Consequences

- The same situation always gets the same difficulty; only label choices can vary, and those can
  be evaluated against expected labels.
- Rebalancing is a YAML change; prompts update themselves.
- Label descriptions must convey order in words, and each label set stays small (3 to 7).

## Amendment (2026-12-05): three kinds of label set

Every set in `labels.yaml` declares its `kind`, named by how a label is picked:

| Kind | Who picks the label | Numbers | Examples |
| --- | --- | --- | --- |
| `choice` (formerly "inbound") | a model, from a menu | a `modifier` per label | `attitude`, `circumstance` |
| `range` (formerly "outbound") | the engine, from a number | `min`/`max` per label, no gaps | `health`, `margin`, `blow`, `distance` |
| `category` | the engine, by name | an optional `modifier` per label | `cover` (+2, +5 AC), `visibility` |

- `modifier` is the number a label adds. The code that reads it decides what it adds to (cover to
  AC, attitude to difficulty); each set's YAML comment says where.
- The translator gains `modifier(set, label)` for choice and category sets. `options()` (the
  menu for prompts) is for choice sets only.
- Lint: a category set has no `min` or `max`; a range set has no gaps; a feature's `cover:` names
  a label in the `cover` set.
