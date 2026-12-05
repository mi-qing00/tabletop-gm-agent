# 0020. Content is strict YAML; Pydantic models are the contract

- Status: accepted
- Date: 2026-12-05

## Context

Content (rulesets, worlds, actions) is written by people and read by the engine. JSON has no
comments; TOML is clumsy for nested trees; Python would make content into code (ADR 0002). YAML
is readable, but PyYAML follows YAML 1.1: `yes`, `no`, `on` and `off` silently become booleans,
and duplicate keys silently overwrite each other.

## Decision

- Content stays YAML.
- The loader is strict: duplicate keys are errors (ADR 0016), and only `true` / `false` are
  booleans (`yes`, `no`, `on`, `off` load as strings).
- Every content file is validated by a Pydantic model; that model is the contract.
- The models are exported as JSON Schema (`schemas/`), so editors with a YAML language server
  autocomplete and flag mistakes while typing.

## Consequences

- Authors get comments and readable nesting without YAML's silent conversions.
- A content change that breaks the schema fails at load, with the file and line.
