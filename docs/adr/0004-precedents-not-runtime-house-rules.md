# 0004. Precedents instead of runtime house rules

- Status: accepted
- Date: 2026-12-03

## Context

Letting the adjudicator save house rules would create one rule per phrasing of the same action,
spread its mistakes, and need curating.

## Decision

Every ruling is logged as a precedent under a normalised key (procedure, skill, target type). The
two or three closest are shown to the adjudicator as non-binding examples. Real house rules are
YAML changes written by people.

## Consequences

- Nothing to curate; a bad ruling only fades in relevance.
- Consistency of numbers comes from formulas (ADR 0001), not from precedents.
