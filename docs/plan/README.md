# Task plans

One file per milestone. Each plan lists tasks in the order to do them; each task has what to
build, where, and acceptance criteria that tests must prove. Design reasons are in `docs/adr/`;
plans only say what to do.

| Plan | Milestone | Status |
| --- | --- | --- |
| [m1.5-foundation.md](m1.5-foundation.md) | Foundation hardening | done (merge its PR before M2) |
| [m2-engine.md](m2-engine.md) | Engine | done: T1 to T14 and R1 to R4 ([pull request](https://github.com/mi-qing00/tabletop-gm-agent/pull/3)); T15 (P2) decided, not built |
| [m2.5-space.md](m2.5-space.md) | Space: positions, paths, sight | done: T1 to T8a and T10 ([pull request](https://github.com/mi-qing00/tabletop-gm-agent/pull/4)); T9 and T11 moved to after M3 |
| [m2.6-knowledge.md](m2.6-knowledge.md) | Knowledge and feature modules | done: T1 to T7 with T2a, T3a, T3b, T5a and T7a ([pull request](https://github.com/mi-qing00/tabletop-gm-agent/pull/5)) |
| [m3-agents.md](m3-agents.md) | Agents: the authored-command workflow | done: T1 to T17 with T10a ([pull request](https://github.com/mi-qing00/tabletop-gm-agent/pull/7)); T18 (P1) and T19 (P2) not built; manual real-model run pending |
| [m4-console.md](m4-console.md) | The game console: play in the browser, inspector, recordings | draft; needs M3 merged first |

A plan is finished when every acceptance criterion has a test, all six checks pass, and the pull
request lists how each task was met.
