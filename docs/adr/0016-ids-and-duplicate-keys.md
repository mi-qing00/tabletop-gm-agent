# 0016. Duplicate keys are rejected; the engine mints generated ids

- Status: accepted
- Date: 2026-12-05

## Context

PyYAML's `safe_load` silently keeps the last of two duplicate keys: a file with `name: Odo`
then `name: Bob` loads as Bob. Generated entities (ADR 0003, `introduce`) will need ids that
cannot collide.

## Decision

- Content is loaded with a YAML loader that raises on duplicate keys, naming the file and line.
- Duplicate entity ids across files stay a linter error.
- An `IdFactory` mints ids for generated entities: `<kind prefix>.<slug>_<n>`, checked against the
  state. Models never choose ids for new entities.

## Consequences

- A duplicate key or id fails at load, never mid-game.
- Generated ids are predictable and safe to replay.
