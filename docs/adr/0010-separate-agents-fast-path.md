# 0010. Separate interpreter and adjudicator; a fast path for authored actions

- Status: accepted
- Date: 2026-12-04

## Context

Merging the two model roles would save one call (about 2 to 5 s per adjudicated turn on
glm-5.3-flash) but makes each harder to evaluate. Common actions do not need adjudication at all.

## Decision

Start with separate interpreter and adjudicator calls, and measure. Actions an authored action
covers (walk, open, buy, a normal attack) skip the adjudicator.

## Consequences

- Each role can be evaluated alone; merging later is a measured decision, recorded in a new ADR.
- Common turns stay as fast and cheap as in v5.
