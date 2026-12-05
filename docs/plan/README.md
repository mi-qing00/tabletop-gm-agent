# Task plans

One file per milestone. Each plan lists tasks in the order to do them; each task has what to
build, where, and acceptance criteria that tests must prove. Design reasons are in `docs/adr/`;
plans only say what to do.

| Plan | Milestone | Status |
| --- | --- | --- |
| [m1.5-foundation.md](m1.5-foundation.md) | Foundation hardening | done: [PR #1](https://github.com/mi-qing00/tabletop-gm-agent/pull/1) |
| [m2-engine.md](m2-engine.md) | Engine: translation, procedures, effects, actions | ready |

Every task ends runnable: it adds or extends a `gm` command that shows the new component working
on the real content, with the commands and their expected output in a `Run it` block.
`tests/cli/test_demos.py` runs those commands, so a broken demo fails CI.

A plan is finished when every acceptance criterion has a test, every `Run it` command works, all
six checks pass, and the pull request lists how each task was met.
