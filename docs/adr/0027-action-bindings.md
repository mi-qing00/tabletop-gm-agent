# 0027. Authored actions bind parameters with structured terms

- Status: accepted
- Date: 2026-12-05

## Context

Authored actions (walk, go, open, buy, attack, wield) are effect-tree templates with parameters.
Writing them with string placeholders such as `"{item.price}"` would need a parser and would fail
only at runtime, against the structured-terms rule of ADR 0001.

## Decision

An action file declares its parameters, its cost (ADR 0024) and a tree. Anywhere in the tree, a
value may be a binding term instead of a literal:

- `{param: item}`: a parameter's value.
- `{param: item, attribute: price}`: an attribute of the entity a parameter names.
- `{param: actor, relation: wielding}`: a relation of that entity.
- `{holder_of: {param: item}}`: who holds an item (ADR 0022).

```yaml
name: buy
cost: action
params: {actor: character, item: item}
tree:
  kind: sequence
  steps:
    - kind: effect
      effect: pay
      params:
        payer: {param: actor}
        payee: {holder_of: {param: item}}
        amount: {param: item, attribute: price}
    - kind: effect
      effect: transfer
      params: {item: {param: item}, to: {param: actor}}
```

Binding terms are a Pydantic union, validated at load. `instantiate(action, args, state)` replaces
them with values and then parses the tree (ADR 0015).

## Consequences

- A misspelt binding fails at load, naming the action file.
- New binding kinds are one model and one resolver function.
