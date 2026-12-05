# Architecture decision records

One short file per decision: the situation, what we chose, and what follows from it.
A decision is never edited away; a later ADR supersedes it and says so.

| ADR | Decision |
| --- | --- |
| [0001](0001-models-choose-labels.md) | Models choose labels; the engine computes numbers |
| [0002](0002-effect-trees-and-registries.md) | Effect trees, one interpreter, registries for extension |
| [0003](0003-procedures-and-consequences.md) | Procedures and a fixed consequence menu |
| [0004](0004-precedents-not-runtime-house-rules.md) | Precedents instead of runtime house rules |
| [0005](0005-turn-transaction-and-event-log.md) | One transaction per turn, and an event log |
| [0006](0006-determinism.md) | Determinism: all randomness through one recorded dice object |
| [0007](0007-layered-dependencies.md) | Layered dependencies, enforced in CI |
| [0008](0008-dnd-stats-two-outcomes.md) | D&D-style stat sheet; two outcomes with critical hooks |
| [0009](0009-entities-as-data.md) | Entities as data with a controller; no player singleton |
| [0010](0010-separate-agents-fast-path.md) | Separate interpreter and adjudicator; a fast path for authored actions |

New ADR: copy [`template.md`](template.md) to the next number.
