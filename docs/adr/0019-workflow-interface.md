# 0019. The turn workflow is an interface

- Status: accepted
- Date: 2026-12-05

## Context

The first workflow is a fixed pipeline: interpret, adjudicate when needed, validate, resolve,
narrate. Other shapes are worth trying later, such as an orchestrator that decides at runtime
which agent to call next, possibly built on LangGraph. Adopting a framework during the first
milestones would add a dependency and a second state model while the engine is still forming.

## Decision

`turn/` defines a `Workflow` interface: `run_turn(state, player_input) -> TurnResult`. The fixed
pipeline is the first implementation. Other workflows (our own orchestrator, or one built on
LangGraph) are further implementations behind the same interface. They use the same agents,
model port, engine and `TurnTransaction`, and the event log stays the source of truth.

## Consequences

- Workflows can be compared on the same eval scenarios and playtests: quality, model calls per
  turn and latency.
- LangGraph can be tried without touching the engine (ADR 0007); its state holds ids and
  references into our state, never a second copy of it.
- A workflow whose path is chosen by a model must record that path in the event log, so turns
  still replay exactly (ADR 0006).
