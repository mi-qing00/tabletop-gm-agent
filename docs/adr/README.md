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
| [0011](0011-map-graph-and-range-bands.md) | Map: a location graph with range bands (superseded by 0023, 0028) |
| [0012](0012-tags-carry-rules.md) | Tags carry rules; the attitude scale |
| [0013](0013-agents-and-prompt-blocks.md) | Agents: one base class; prompts from blocks with toggles |
| [0014](0014-immutable-entities.md) | Entities are immutable; effects return copies |
| [0015](0015-typed-effect-trees.md) | Effect trees are typed Pydantic nodes |
| [0016](0016-ids-and-duplicate-keys.md) | Duplicate keys are rejected; the engine mints generated ids |
| [0017](0017-code-style.md) | Google Python style, enforced by ruff |
| [0018](0018-registry-class.md) | One Registry class for every registry |
| [0019](0019-workflow-interface.md) | The turn workflow is an interface |
| [0020](0020-content-format.md) | Content is strict YAML; Pydantic models are the contract |
| [0021](0021-characters-levels-and-weapons.md) | Characters: levels, proficiency and weapons |
| [0022](0022-items-inventories-and-coins.md) | Items, inventories and coins |
| [0023](0023-exits-and-conditions.md) | Exits are objects with conditions; conditions are shared |
| [0024](0024-combat-turns.md) | Combat turns: initiative, movement and an action |
| [0025](0025-monster-behaviours.md) | Monster turns come from scripted behaviours |
| [0026](0026-engine-entry-point-and-outcomes.md) | One engine entry point; outcomes as a contract |
| [0027](0027-action-bindings.md) | Authored actions bind parameters with structured terms |
| [0028](0028-scales-and-scene-geometry.md) | Space at three scales; scenes have geometry |
| [0029](0029-movement-paths-and-sight.md) | Movement, pathfinding and sight |
| [0030](0030-naming.md) | Naming: one meaning per word; a glossary |
| [0031](0031-templates-and-layouts.md) | Templates and layouts |
| [0032](0032-modes-turn-loop-and-controllers.md) | Modes, the turn loop and controllers |
| [0033](0033-how-npcs-act.md) | How GM characters act: menus, tiers and triggers |
| [0034](0034-agent-roles-and-workflows.md) | Agent roles and workflows |
| [0035](0035-prompts-blocks-and-briefings.md) | Prompts: versioned instructions, briefings and forms |
| [0036](0036-agent-call-log-and-replay.md) | The agent call log and replay |
| [0037](0037-knowledge-and-revealing.md) | Knowledge: facts, revealing and handles |
| [0038](0038-feature-modules.md) | Feature modules |
| [0039](0039-observability.md) | Observability: LangSmith traces and a live game console |
| [0040](0040-game-console.md) | The game console: server, frames and recordings |

New ADR: copy [`template.md`](template.md) to the next number.
