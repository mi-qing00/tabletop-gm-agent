# 0015. Effect trees are typed Pydantic nodes

- Status: accepted
- Date: 2026-12-05

## Context

The skeleton's interpreter walked plain dictionaries. A typo in a tree (`"sequnce"`) was found
only when that branch ran, if at all.

## Decision

Trees are a Pydantic discriminated union of node types: `Leaf` (an effect and its parameters),
`Sequence`, and `Resolve` (a procedure plus outcome branches, added with procedures). More node
types (`ForEach`, `IfTag`) are added only when a feature needs them. Trees are parsed before they
run, from YAML (authored actions) or from the consequence builders.

## Consequences

- A malformed tree fails at parse time, naming the node.
- The interpreter is a `match` over node types, checked by pyright.
