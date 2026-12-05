# Task plans

One file per milestone. Each plan lists tasks in the order to do them; each task has what to
build, where, and acceptance criteria that tests must prove. Design reasons are in `docs/adr/`;
plans only say what to do.

| Plan | Milestone | Status |
| --- | --- | --- |
| [m1.5-foundation.md](m1.5-foundation.md) | Foundation hardening | done (merge its PR before M2) |
| [m2-engine.md](m2-engine.md) | Engine | T1 to T14 done on `m2-engine-v2`; review fixes R1 to R4 next; T15 (P2) decided, not built |
| [m2.5-space.md](m2.5-space.md) | Space: positions, paths, sight | ready after M2 merges |

A plan is finished when every acceptance criterion has a test, all six checks pass, and the pull
request lists how each task was met.
