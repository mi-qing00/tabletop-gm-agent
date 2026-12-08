# 0032. Modes, the turn loop and controllers

- Status: accepted
- Date: 2026-12-05
- Supersedes: the combat-only turn structure of ADR 0024, `Engine.next_turn` (ADR 0026), and the
  engine calling behaviours (ADR 0025)

## Context

In M2, turns existed only in combat, and `Engine.next_turn` both advanced combat and ran GM
characters' behaviours. A real table works differently: the GM describes a scene, players say
what they do, others respond, and combat only adds a strict order and a budget per turn. Who
answers for a character (the player, a script, a model) should not be decided inside the
engine, and nothing about turn order should be hard-coded.

## Decision

**Modes are data.** `content/rulesets/basic/modes.yaml` defines each mode's turn order and
per-turn budget:

```yaml
freeform:                      # exploration and social play
  order: player_led            # the player acts; triggered characters react afterwards
  budget: none                 # one message may run several commands
combat:
  order: initiative            # d20 + dex; ties by dex score, then id (ADR 0024)
  budget: {movement: speed, actions: 1}
```

- Order strategies (`player_led`, `initiative`) and budget rules are registered code; modes
  choose them.
- The state holds the current mode, the turn order, the round and whose turn it is.

**Turns and rounds in every mode.**

- In `player_led` order, a round is: the player's turn (one message), then one reaction turn for
  each character whose trigger fired (ADR 0033), nearest first, then by id.
- In `initiative` order, a round is every participant once.
- Mode changes are rules in the ruleset: an allowed harmful action, or a hostile character
  qualifying to take part (ADR 0024), switches to `combat`; combat ending switches back to
  `freeform`.

**The engine runs commands; it does not decide who answers.** Its interface is:

- `whose_turn(state) -> TurnView`: who acts now, in which mode, with what budget left;
- `execute(state, actor, command, args, dice) -> CommandResult` (ADR 0030);
- `end_turn(state, dice) -> CommandResult`: the next character in order; a new round when the
  order wraps; mode changes and joining (ADR 0024) applied here.

**Controllers answer for characters.** A `Controller` has
`choose(state, actor) -> CommandChoice | None`. Implementations:

- player: waits for the player's message (M4);
- behaviour: a registered script (ADR 0025);
- agent: a model (M3).

A character's `controller` field names one. The **loop lives in the pipeline** (the top layer),
so the engine never imports agents or behaviours:

```text
loop:
  turn = engine.whose_turn(state)
  choice = controllers[turn.actor].choose(state, turn.actor)
  if choice: state = engine.execute(state, turn.actor, choice...).state
  if the turn is over or choice is None: state = engine.end_turn(state).state
```

Until M4, tests drive this loop with a small helper in `pipeline/loop.py`.

## Consequences

- Combat is one entry in `modes.yaml`, not a special code path.
- Moving a GM character from a script to a model is a content change: `controller: gm_agent`.
- The engine stays testable without any controller.
- Out of combat, turns are short and few: only the player and triggered characters act.

## Amendment (2026-12-06)

- **A refusal never ends a player's turn.** A refused command spends nothing, so the player may
  choose again, in freeform and in combat. The player's turn ends when the player controller
  chooses nothing (in M4: the message is fully handled), when it runs `end_turn`, or when the
  budget is spent.
- **A refusal ends a GM character's turn**, and is kept in the results (ADR 0025 amendment). This
  stops a controller that keeps choosing refused commands from looping.
- **Modes are checked twice:** `gm-lint` reports unregistered order and budget names to authors,
  and `Engine` construction fails on them, so a bad mode never reaches play.

## Amendment (2026-12-07): when a player's turn ends

- A player controller can answer **waiting** (no input yet) as well as a command or nothing more.
- **The mode decides** what a fully handled message means, as data in `modes.yaml`:
  `player_turn: per_message` (freeform: the message ends the player's turn, then triggered
  characters react) or `player_turn: until_spent` (combat: the loop pauses and waits for the next
  message; the turn ends only on `end_turn` or when the budget is spent).
- In combat the narrator can therefore say what is left ("you still have your action"), and a
  player may type a turn in pieces.
- A refusal still never ends a player's turn, in either mode.
- The console runs the loop once per message (ADR 0040): it returns when the player must act
  again, whether because the turn ended or because the controller is waiting.
