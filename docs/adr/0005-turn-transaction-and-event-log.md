# 0005. One transaction per turn, and an event log

- Status: accepted
- Date: 2026-12-04

## Context

A turn can run several effects. A refusal or a crash halfway must not leave half-applied state, and
every outcome must be explainable afterwards.

## Decision

`TurnTransaction` copies the state; effects change the copy and record events; the turn commits the
copy and its events together, or rolls back and returns the original untouched. Every event carries
`caused_by` and the content and prompt versions.

## Consequences

- Refused steps cost nothing to undo.
- State can be rebuilt from events, and "why did this happen" walks back through `caused_by`.
