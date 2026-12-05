# 0002. Effect trees, one interpreter, registries for extension

- Status: accepted
- Date: 2026-12-03

## Context

In v5 each of four verbs held its own rules inside its tool, so new kinds of action needed new code
in several places.

## Decision

State changes are small effect primitives (damage, set_tag, transfer ...) composed into trees
(`sequence`, later `resolve`). Authored actions and adjudicated rulings both become trees and run
through one interpreter. Effects, procedures and consequences each register themselves by name.

## Consequences

- Adding an effect is one module and one test; nothing else changes.
- Parameter schemas are exported from the registry, so prompts cannot drift from code.
- Every effect returns a structured result, which narration and checks read instead of prose.
