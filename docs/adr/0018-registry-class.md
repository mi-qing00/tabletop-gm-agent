# 0018. One Registry class for every registry

- Status: accepted
- Date: 2026-12-05

## Context

The skeleton had three copies of the same registration code (effects, procedures,
consequences), each a module-level dictionary that tests could not isolate. Prompt blocks and
lint rules will need registries too.

## Decision

`core.registry.Registry[T]` provides `register(name)` (a decorator), `get(name)`, `names()` and a
duplicate check. Each extension point creates one instance. Tests can create their own instance
instead of touching the shared one.

## Consequences

- One implementation, tested once.
- Adding a new kind of extension point is one line.
