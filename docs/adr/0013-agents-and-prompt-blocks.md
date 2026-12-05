# 0013. Agents: one base class; prompts from blocks with toggles

- Status: accepted
- Date: 2026-12-05

## Context

The four model roles (interpreter, adjudicator, NPC voice, narrator) differ in what they see and
what they return, not in how they call the model. Prompt engineering will be a large part of
testing, so changing what a prompt contains must be cheap and measurable.

## Decision

- One `Agent` base class runs fixed steps: build the prompt, call the model port, parse the reply
  into the role's output schema, validate, retry once with the error. Roles subclass it once and
  supply data (template, block config, schema) plus optional hooks. No deeper hierarchy.
- A prompt is a template with named slots, filled by **blocks**. Each role has a `prompt.yaml`
  that switches blocks on or off and sets their options and a size budget.
- Block renderers are registered functions (`@block("precedents")`), each a small tested function
  from state to text.
- Evals can override toggles per run. Every call logs the prompt hash, the blocks that were on
  and the prompt size.

## Consequences

- "Does this block help?" becomes an A/B comparison in an eval, not a prompt rewrite.
- Shared logic (building, parsing, retrying, tracing) exists once.
- A behaviour change can be traced to the prompt change that caused it.
