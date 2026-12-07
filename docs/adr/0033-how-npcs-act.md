# 0033. How GM characters act: menus, tiers and triggers

- Status: accepted
- Date: 2026-12-05

## Context

GM characters (NPCs) need to act without being as powerful as the player and without a model
call for every character after every message. Model calls are slow, and an NPC with the full
command set could act in ways the story did not intend.

## Decision

**Same rules, smaller menu.** Every command a GM character uses runs through `Engine.execute`
and is checked exactly as a player's is. What it may use is limited by its template:

```yaml
menu: [talk, trade, give, refuse, flee]    # the only commands it may use
```

- `execute` refuses a GM character's command that is not on its menu with `not_on_menu`.
- Every character whose controller is not `player` must have a menu (lint). An unlimited GM
  character is never the default.
- **Narrative commands** (`talk`, `refuse`) change nothing in the state; they record what a
  character did so the narrator can describe it.
- **Controllers are names**: `player`, a registered behaviour, or a reserved agent name
  (`gm_agent`, real from M3). `gm-lint` runs above every layer, so it checks controller names
  and mode orders against the filled registries. Until M3, tests give the loop a stub `gm_agent`
  that chooses nothing.
- A refused scripted reaction is recorded in the results and the log, like a refused behaviour
  choice (ADR 0025 amendment).
- Some commands exist only for GM characters (`refuse`, `flee`, `call_for_help`); they are
  ordinary command files that only some menus list.
- Menus are small, usually 3 to 6 commands, which also makes a model's choice faster and more
  accurate.

**Four tiers, cheapest first.**

| Tier | Decides | Model calls | Example |
| --- | --- | --- | --- |
| routine | the engine, from a standing order | 0 | follow, stay, guard |
| scripted reaction | a rule: trigger, then response | 0 | `item_taken: refuse` |
| behaviour | a registered script choosing from the menu | 0 | `aggressive` in combat |
| agent reaction | a model choosing from the menu | 1, its own call | Odo answering a question |

**Triggers decide whether a GM character acts; controllers decide what.** A model is never
asked "do you want to act?". Triggers are checked after each command:

- `addressed`: it is the target of a command (`talk`, `trade`, `give`, an attack);
- `item_taken`: an item it holds or guards changes hands without its consent;
- `harmful_in_view`: a harmful command happens where it can see (ADR 0029);
- `named` (M3): the interpreter reports it was mentioned in the player's message;
- time-based triggers wait for a time system.

A template maps triggers to responses:

```yaml
reacts_to:
  item_taken: refuse            # scripted: runs the `refuse` command
  harmful_in_view: join_combat  # scripted: takes part in combat (ADR 0024)
  addressed: agent              # asks its controller (a model in M3)
```

**Agent reactions use their own model call**, after the engine has run the player's command and
before the narrator. Before the call, the engine pre-checks each command on the menu and offers
only those that would succeed now, so the agent cannot pick a refused command. The narrator then
describes what actually happened.

**Routines are standing orders run by the engine**, not decisions: `follows: pc.traveler` moves
the follower after its leader moves, stopping within 10 ft. Routines pause in combat, where turns
take over. A player command (`order`) can change a party member's routine.

**Build order.**

- With the turn loop (M2.5): menus and `not_on_menu`; triggers `addressed` and
  `harmful_in_view`; scripted reactions; behaviours as controllers.
- M3: agent reactions (their own call, menu as a catalogue: ADR 0035 amendment), the `named`
  trigger, briefings.
- After M3: routines (`follow`, `stay`, `guard`), party orders, `item_taken`.

## Consequences

- A message with no agent reaction costs the same model calls as before (interpreter, narrator);
  each agent reaction adds one.
- GM characters cannot cheat the rules or exceed their menu.
- Most NPC behaviour is content (menus, reactions), not code.
