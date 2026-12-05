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
