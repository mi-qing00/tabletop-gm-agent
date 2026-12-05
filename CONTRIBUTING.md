# Contributing

How code is written and merged in this repository. The checks in CI enforce most of it.

## Workflow

- Work on a branch; merge into `main` by pull request once CI is green.
- One task per commit where possible; the commit message names what changed and why.
- A change to a design decision needs a new ADR in `docs/adr/` (copy `template.md`). Never edit
  an accepted ADR away: supersede it.

## Style: Google Python Style Guide

We follow the [Google Python Style Guide](https://google.github.io/styleguide/pyguide.html).
The points that matter most here:

### Docstrings

Every public module, class, function and method has one. Summary line first, then sections.

```python
def roll(self, sides: int) -> int:
    """Rolls one die and records the result.

    Args:
        sides: Number of faces on the die. Must be at least 1.

    Returns:
        The rolled value, between 1 and `sides`.

    Raises:
        ValueError: If `sides` is less than 1.
        DiceExhausted: If replaying and no recorded rolls are left.
    """
```

### Comments

- Explain **why**, not what. Code shows what.
- A design choice cites its ADR:
  `# Design: refusals raise so the turn rolls back whole (ADR 0005).`
- Deliberate exceptions to a rule say so:
  `# Mutating the working copy is safe here: it belongs to this transaction (ADR 0005).`

### TODOs

Always an owner and a milestone, so they can be found and scheduled:

```python
# TODO(qing): M3 - add on_critical_success / on_critical_failure to Resolve.
```

### Naming and structure

- Modules and functions `snake_case`, classes `PascalCase`, constants `UPPER_SNAKE_CASE`.
- Functions are verb phrases (`build_prompt`, `is_adjacent`); booleans read as questions
  (`is_defeated`, `has_tag`).
- Lines at most 80 characters.
- Early returns instead of deep nesting; functions under about 40 lines.
- No magic numbers: a named constant, or better, ruleset data.
- Type annotations on everything; pyright runs in strict mode. No `Any` without a comment saying
  why.

## Project rules

These come from the ADRs and are easy to break by accident:

| Rule | ADR |
| --- | --- |
| Lower layers never import higher ones; the engine never imports `agents` | 0007 |
| No `random`, `time` or `datetime` outside `core/dice.py` | 0006 |
| Models choose labels; numbers come from ruleset formulas | 0001 |
| Entities are frozen; effects return copies | 0014 |
| State changes only inside a `TurnTransaction` | 0005 |
| A new monster, item or formula is YAML in `content/`, not code | 0002 |
| Every registry uses `core.registry.Registry` | 0018 |

## Tests

- Named for the behaviour they check: `test_hp_never_goes_below_zero`, not `test_damage_2`.
- Arrange, act, assert, in that order, separated by a blank line when the test is long.
- Unit tests build small states in code (`tests/conftest.py`), not from `content/`.
- Seeded dice only. A test that can fail by chance is a bug.
- Every acceptance criterion in a task plan has at least one test.
