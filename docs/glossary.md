# Glossary

One meaning per word (ADR 0030). Use these terms in code, content, docs and prompts. A new term
gets an entry here in the same pull request that introduces it. "Formerly" gives older names;
accepted ADRs written earlier still use them.

## World and content

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **entity** | Anything in the game state with an id | `Entity` | template |
| **type** | What an entity (or a tree node, a label set, an event, a requirement part or a formula term) is. Entity types: `character`, `item`, `feature`, `location`. Formerly `kind` | `type` | |
| **character** | An entity that can take turns: the player character or a GM character | `type: character` | |
| **player character** | The character the player controls | `controller: player` | |
| **GM character** | A character run by the GM side: a behaviour now, an agent later. Older ADRs say "creature" or "NPC" | `controller: <behaviour or agent>` | |
| **item** | A thing that can be held or lie somewhere, such as the sword. Coins are an attribute, not items | `type: item` | |
| **feature** | A fixed object in a location: a gate, a pillar, a table, a wall section | `type: feature` | |
| **location** | A place. It may have a `parent` (the location containing it) and may have a `size` (then it holds things on a grid). Replaces "site", "scene" and "region" | `type: location` | |
| **size** | A location's bounding box in feet; outside it is wall. Also a feature's footprint when facing north | `size: [width, depth]` | |
| **template** | A reusable entity definition placed any number of times (ADR 0031) | `tpl.*`, `content/templates/` | entity |
| **layout** | A location's starting placements: which template or entity, where, facing which way | `layout:` | live positions |
| **placement** | One layout entry: `template` or `entity`, `at`, optional `facing`, `size`, `id`, `overrides` | | |
| **position** | Where an entity is now: the north-west corner of its square. Lives in the game state | `position` | layout |
| **facing** | A placement's rotation: `north`, `east`, `south`, `west` | `facing` | |
| **exit** | A way out of a location: where it leads, its square, an optional requirement and blocker | `Exit`, `exits:` | |
| **ruleset** | The rules as data: commands, tags, labels, modes, formulas, tables | `content/rulesets/` | world |
| **world** | One adventure's locations, entities and templates | `content/worlds/` | ruleset |
| **attribute** | A named value on an entity: `hp`, `coins`, `open`, `attitude`, `speed` | `attributes` | tag |
| **relation** | A link to another entity: `location`, `wielding`, `parent`, `follows` | `relations` | |
| **inventory** | The items a character holds | `inventory` | |
| **tag** | A named state with rules attached: `protected`, `defeated`, `prone`. D&D's conditions are tags | `tags`, `tags.yaml` | requirement |
| **requirement** | A check that must hold, such as "the gate is open". Formerly *condition* | `Requirement`, YAML `requires:` | tag |
| **policy** | Whether a type of command is allowed against an entity (`harmful: forbid`) | `policy_for` | precedent |
| **precedent** | A recorded past ruling the adjudicator reuses (M3) | | policy |

## Labels

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **label** | A word a model chooses or reads instead of a number | | tag |
| **label set** | A named group of labels in `labels.yaml` | | |
| **choice set** | A model chooses from it; each label has a modifier (`attitude`, `circumstance`). Formerly "inbound" | `type: choice` | |
| **range set** | The engine computes it from a number, with no gaps (`health`, `margin`, `blow`, `distance`). Formerly "outbound" | `type: range` | weapon range |
| **category set** | The engine assigns it by name, with an optional modifier (`cover`, `visibility`) | `type: category` | |
| **modifier** | The number a label adds; the code that reads it decides what it adds to | `modifier`, `Translator.modifier` | |
| **attitude** | How a GM character feels toward the player: `hostile` to `charmed` | attribute `attitude` | harmful |

## Commands and effects

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **command** | An authored, named thing a character can do: `buy`, `attack`, `walk`. Formerly *action* (file) | `content/.../commands/*.yaml` | action |
| **narrative command** | A command that changes nothing and records what a character did, for the narrator: `talk`, `refuse` | | |
| **action** | The 5e per-turn action in combat; what `cost: action` spends | `cost: action` | command |
| **cost** | What a command spends in a turn: `action` or `free`. Movement is spent in feet | `cost` | |
| **menu** | The commands a GM character may use; anything else is refused with `not_on_menu`. Every GM character needs one (lint, ADR 0033) | `menu:`, `Entity.menu` | |
| **binding** | How a command's tree reads its arguments: `{param: item, attribute: price}` | binding terms | |
| **effect** | One primitive state change: `damage`, `move`, `pay`, `transfer` | `@effect`, `effects/` | consequence |
| **effect tree** | The nodes a command runs: `effect` leaves, `sequence`, `resolve` | `Leaf`, `Sequence`, `Resolve` | |
| **harmful** | The category of effects and procedures that harm their target; policies apply. Formerly *hostile* (category) | `HARMFUL` | hostile |
| **target** | The parameter naming who a harmful effect or procedure acts on | `target` | |
| **procedure** | A dice rule: `check`, `attack`, `contest`, `save`, `initiative` | `@procedure`, `procedures/` | |
| **delegating procedure** | A procedure that hands back resolutions instead of one of its own, such as `inspect` (one per skill); its `resolve` node has no branches | `delegates=True`, `branch_problems` | procedure |
| **resolution** | The record of one procedure run: rolls, verdict, margin, effects, health before and after. Formerly *Outcome* | `Resolution`; events `resolution`, `resolution_settled` | command result |
| **verdict** | `success` or `failure`. Formerly the `outcome` field | `Verdict` | |
| **critical** | A natural 20 or 1 on an attack or check | `critical` | |
| **margin** | How far a roll beat or missed its difficulty, as a label | range set `margin` | |
| **blow** | How hard a hit landed, as a label | range set `blow` | |
| **refusal** | Why a command did not happen, with a reason code; no entity or module data changes. A refused attempt that addresses someone records `command.refused` and queues their reaction (ADR 0026 amendment) | `Refusal` | |
| **consequence** | One entry on the adjudicator's menu: harm, cost, complication (M3) | `consequences/` | effect |

## Engine and time

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **engine** | Runs commands and keeps the turn order | `Engine.whose_turn`, `execute`, `end_turn` | pipeline |
| **command result** | What `execute` returns: state, events, resolutions, refusal. Formerly *TurnOutcome*, *ActionResult* | `CommandResult` | resolution |
| **command transaction** | Runs one command all or nothing | `CommandTransaction` | |
| **command context** | What effects receive while a command runs: state, dice, events, ruleset | `CommandContext`, `EffectContext` | briefing |
| **event** | One immutable log entry, id `e<n>`, with its `type`, `command`, `round`, `turn_of`, `actor` | `Event` | |
| **event log** | All events, append-only | | |
| **transcript** | Game memory: one entry per message with the player's words, route, steps, why they stopped, NPC lines, GM asides and narration; independent of telemetry (ADR 0035 amendment) | `pipeline/transcript.py`, `sessions/<session id>/transcript.jsonl` | trace, event log |
| **transcript view** | The transcript entries one actor witnessed: it was in the player's location at the message's start or end, or words were addressed to it | `TranscriptView` | see as |
| **message** | What the player typed; one or more commands (M4) | | command |
| **round** | Everyone in the turn order goes once. Durations count rounds of the current combat and end with it | `round`, `until_round` | turn |
| **turn** | One character's go; what it may spend is set by the mode | `whose_turn`, `end_turn` | round |
| **mode** | A set of turn rules: `freeform` (player-led, no budget) or `combat` (initiative, movement plus one action) | `modes.yaml`, `Mode` | |
| **order strategy** | Registered code a mode names to order its turns: `player_led`, `initiative` | `ORDERS` | turn order |
| **turn order** | The current mode, who takes turns in what order, the round, whose turn it is and what it has spent; stored in the state | `TurnOrder`, `GameState.turn_order` | initiative |
| **budget** | What one turn may spend: feet of movement and actions; `none` in freeform | `Budget`, `Used` | |
| **turn view** | What `whose_turn` returns: actor, mode, round, feet and actions left | `TurnView` | turn order |
| **controller** | What answers for a character: `player`, a registered behaviour, or an agent name such as `gm_agent` (M3). The entity's `controller` field names one | `controller:`, `Controller.choose`, `BehaviourController` | |
| **command choice** | The command and arguments a controller picks | `CommandChoice` | ruling |
| **turn loop** | Asks whose turn it is, asks that character's controller, has the engine run the choice; ends a GM character's turn when nothing is chosen or it is refused, and a player's turn as the mode's player turn says | `pipeline/loop.run` | |
| **player turn** | A mode's rule for when the player's turn ends: `per_message` (freeform) ends it once a message's commands are done, if one was carried out; `until_spent` (combat) only on `end_turn` or a spent budget. A refusal never ends it. Also the loop's report whether the player's turn is `new` or `continues` | `Mode.player_turn`, `Ran.player_turn` | turn |
| **waiting** | A player controller's answer that it has nothing yet; the turn loop returns at once | `WAITING` | none (nothing more) |
| **pipeline** | The top layer: runs the turn loop and asks controllers (M4) | `pipeline/` | engine |
| **replay** | Re-running with recorded dice; a session replay (`play --replay`) also plays the player's words again, rolls from the saved seed and answers every model call from the call log, calling no model | `Dice(replay=...)`, `pipeline/play.replay`, `RecordedModel` | |
| **play file** | A played session's `play.json`: the world, starting style and dice seed a replay needs beside the transcript and call log | `PlayFile`, `sessions/<session id>/play.json` | trace file |
| **golden replay** | A recorded scenario compared event by event | `tests/replay/golden/` | |

## Combat and space

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **combat** | The mode with initiative order and a budget per turn | mode `combat` | |
| **participant** | A character in the combat turn order | `procedures/participation.py` | |
| **join distance** | How near a hostile character must be to a player character taking part, and seeing them, to join a fight (30 ft) | `join_distance` in `ruleset.yaml` | reach |
| **initiative** | The roll that orders a fight's turns; its totals are kept so latecomers can be placed | `procedures/initiative.py`, `TurnOrder.initiative` | turn order |
| **hostile** | (attitude) a GM character that wants the player harmed; (relation) a player and a hostile GM character, for paths | attitude `hostile` | harmful |
| **defeated** | At 0 hp: cannot act; harmful commands against it are refused | tag `defeated` | |
| **behaviour** | A scripted controller choosing from a menu | `behaviours/` | agent |
| **speed** | Feet a character may move per combat turn | attribute `speed` | |
| **movement** | Feet moved and left this turn | `feet_moved`, `feet_allowed` | move |
| **move** | The effect that changes position, with modes `toward`, `away_from`, `through` | effect `move` | intent |
| **stop_moving** | The question `move` asks at each square: stop here? Out of combat the engine answers "would combat start here?"; by default never | `CommandContext.stop_moving` | budget |
| **dash** | Spends the action for a second speed of movement | `grants_move` | |
| **reach** | How close a melee attack must be (5 ft by default) | `reach` | range |
| **range** (weapon) | How far a ranged weapon shoots | `range` | range set |
| **distance label** | `engaged` (5 ft), `near` (30), `far` (120), `distant` | range set `distance` | position |
| **grid** | A sized location's 5-ft squares, with what blocks movement and sight on them now; built from the state, never stored | `Grid`, `core/space/grid.py` | layout |
| **footprint** | The squares a feature covers: its `position`, `size` and `facing` | `Entity.footprint` | size |
| **path** | The squares a move steps through | `core/space/path.py` | route |
| **route** | The exits a `travel` takes between locations | | path |
| **sight** | Whether one entity can see another, and with what cover | `sees`, `visible_from` | |
| **cover** | How much an obstacle protects: `none`, `half`, `three_quarters` | category set `cover` | |

## GM characters (ADR 0033)

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **trigger** | A rule that gives a GM character a reason to act: `addressed`, `harmful_in_view` (built); `item_taken`, `named` (later) | `reacts_to:` keys, `Trigger`, `procedures/triggers.py` | |
| **addressee** | Who a command's attempt speaks to, for the `addressed` trigger: its `addresses:` binding, else its `target` argument. A refused attempt still addresses (ADR 0037) | `addresses:`, `addressee` | target |
| **reaction** | A GM character's turn caused by a trigger; in `player_led` order it follows the players' turns, one per character per round | `Reaction`, `TurnOrder.reactions` | routine |
| **join_combat** | The response that puts a character in a fight that is on or starting, wherever it stands | `reacts_to: {harmful_in_view: join_combat}` | join distance |
| **scripted reaction** | A trigger mapped directly to a command, with no model | `reacts_to: {item_taken: refuse}` | agent reaction |
| **agent reaction** | A trigger answered by a model choosing from a pre-checked menu, in its own call (M3) | `reacts_to: {addressed: agent}` | |
| **routine** | A standing order the engine carries out with no decision: `follow`, `stay`, `guard` (after M3) | `follows` relation | behaviour |

## Agent workflow (ADR 0034 to 0036)

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **role** | One agent job with its own prompt: interpreter, adjudicator, director, roleplay, narrator | `content/agents/roles.yaml` | |
| **interpreter** | The mechanical role that reads the player's message, chooses a route and steps, or asks a question back. Also called the router | `agents/interpreter.py` | adjudicator |
| **route** | Which workflow handles a message: `action`, `question`, `meta`, `clarify` | `pipeline/routes.py` | path, route (travel) |
| **workflow** | The code a route runs; returns a `MessageResult` | `ROUTES`, `pipeline/routes.py` | |
| **step** | One command (or unmatched intent) from a message, run in order | `Step` | turn |
| **unmatched step** | Something the player wants that no command covers; refused in M3, adjudicated from M3b | `Step.unmatched` | |
| **fast path** | A deterministic parser that matches obvious commands and skips the interpreter | `pipeline/fast_path.py` | |
| **synonym** | Another verb or verb phrase a player may type for a command, for the fast path | `synonyms:` in a command file | |
| **step runner** | The player's controller for one message: gives its steps in order and stops at the first refusal or interruption | `StepRunner` | |
| **attempt** | One command a controller chose, with the engine's result, refused or not | `Attempt`, `run(on_attempt=)` | command result |
| **narration style** | How the narrator tells things, as instruction blocks plus a length in words; chosen per session, switched by `meta` | `content/agents/styles.yaml`, `Style` | rendering |
| **resolved step** | A step whose handles the pipeline has turned into author ids, ready for the engine | `ResolvedStep` | step |
| **adjudicator** | The mechanical role that rules whether an unmatched step can be tried and how (M3b) | | interpreter |
| **director** | The creative role that chooses stakes on success and failure from the consequence menu, before the roll (M3b) | | narrator |
| **roleplay** | The creative role run once per triggered GM character, choosing from its pre-checked menu and speaking a line | `agents/roleplay.py`, controller `gm_agent` | behaviour |
| **line** | Words a GM character says aloud, chosen by roleplay with its command; kept in the transcript and quoted verbatim by the narrator | `Line`, `Spoken`, `RoleplayReply.line` | narration, GM aside |
| **narrator** | The creative role that portrays what happened, in a narration style; the in-fiction voice | `agents/narrator.py` | director |
| **GM aside** | The out-of-fiction voice: the interpreter's question or note about the player's input, shown as is | `clarify` route | narrator |
| **aside mode** | The narrator answering a `question` route out of character, from what the player could know; spoken as a GM aside with `reason: question` | `answer_aside`, `narrator/v1/aside.yaml` | narration |
| **faithfulness check** | The checks on a narration or aside, each retried once: no mechanics numbers, every line quoted verbatim, no name or handle the player does not know | `narration_problem` | validation |
| **fallback** | The in-fiction line said when an agent fails twice (hook 8) | `fallback` in `styles.yaml` | GM aside |
| **interruption** | Why a message's steps stopped early: refused, stopped short, mode changed, unmatched | `MessageResult` | refusal |
| **narration style** | A preset of instruction blocks and a length budget: `simple`, `immersive` | `content/agents/styles.yaml` | |
| **instruction block** | A versioned, static part of a role's system message | `content/agents/prompts/<role>/<version>/` | briefing block |
| **briefing block** | A part of the user message rendered from the state for one call, with a token budget | `briefing/` | instruction block |
| **rendering** | How a role's briefing blocks are written: `structured` sections for mechanical roles, `prose` for creative ones (ADR 0035 amendment) | `Rendering`, `prompt.yaml` | narration style |
| **size report** | Tokens per briefing block, per role, per moment, from the briefing samples; over-budget blocks are flagged, not cut | `test-results/briefings/size_report.md` | |
| **command catalogue** | The commands a role may use, with what each does and how to fill its parameters; never pre-filled targets | `catalogue` block | menu |
| **parameter hint** | How the command catalogue says to fill one parameter, by parameter name or else by type | `content/agents/catalogue.yaml` | |
| **story number** | A number the actor may be told because it is disclosed, such as coins or a told price; every other number (hit points, armour, difficulties, modifiers, rolls) is a mechanics number and never reaches a briefing | | |
| **briefing sample** | Every role's rendered prompt at one moment of a scenario, for review | `python -m tabletop_gm.briefings`, `test-results/briefings/<moment>/<role>.md` | snapshot (a state) |
| **moment** | A point in a scenario, named, given as how many messages have been played | `--at name=messages` | turn |
| **stress room** | A copy of the scenario's start with ten more characters and fifteen more items where the player stands, to size blocks at their worst | `crowd` | |
| **fact handle** | How a briefing names a fact or disclosed attribute so an agent can pass it back: `sword.price`, or `lair` for the actor's own; resolved to a ref, refusing one the actor was never shown | `fact_handle`, `resolve_fact_handle` | ref |
| **offered** | Whether a catalogue lists a command to an actor: it is `for` that actor (`player`, `gm` or `any`) and allowed in the current mode | `CommandFile.offered`, `for:`, `modes:` | menu |
| **cause** | The command or refused attempt that fired a reaction, kept with it so the reacting character is told what it reacts to | `Cause`, `Reaction.cause` | trigger |
| **collapse** | How `in_view` fits its budget without dropping anything: alike unknown things share a line, then far unknown items shrink to a line of handles; characters never collapse | `_fit_in_view` | cut |
| **happened** | One command of a message as the narrator is told it: actor, command, arguments as handles, refusal, result | `Happened` | event |
| **form** | A role's structured reply, a Pydantic model sent as a function-calling schema | `Interpretation`, ... | |
| **persona** | A GM character's persona card: Markdown with the sections Who, Voice, Wants, Fears and Relationships, for its roleplay briefing; never secrets, which are `never` facts | `persona:`, `ruleset/persona.py`, `<world>/personas/` | notes |
| **knows** | What a GM character knows, for its roleplay briefing | `knows` | |
| **story outline** | A world's secret objective, threats, arc stages and NPC motivations; read in parts by roles | | task plan |
| **call log** | One JSON line per model call, separate from the event log: call id, message id, role, prompt version, provider, model, briefing hash, every attempt's reply, validity, attempts, latency, tokens; the prompt too with `--log-prompts` | `agents/call.py`, `sessions/<session id>/calls.jsonl` | event log |
| **call id** | Names one agent call: `<message id>/agent<n>`, n from 1 per message; its run key | `Caller.next_call_id` | command id |
| **agent failure** | A role call that gave no usable reply: `invalid_reply` (two unusable replies) or `model_unavailable` (the provider failed after its retry) | `AgentFailed.reason` | refusal |
| **provider** | An API that answers roles, named in the roles file with the environment variable holding its key | `Provider`, `content/agents/roles.yaml` | model |
| **recorded model** | A client that replays a call log instead of calling a provider | `RecordedModel` | `FakeModel` |

## Agents (M3)

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **agent** | A role run by a model (see Agent workflow) | `agents/` | behaviour |
| **intent** | What the interpreter reads the player as wanting | | move |
| **briefing** | The briefing blocks of one call: what the agent is told about the state. Formerly "context per agent" | `briefing/` | command context |

## Knowledge and modules (ADR 0037, 0038)

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **fact** | A descriptive truth with an id, text and a reveal rule; on an entity or standalone (a clue) | `facts:`, `content/worlds/<w>/facts/` | attribute |
| **reveal rule** | How a fact becomes known: `sight`, `told`, `inspect`, `read`, `never` | `reveal:` | |
| **disclosed attribute** | Engine data that can become known, such as a price or a name | `disclose:` | fact |
| **notes** | Author-only comments on an entity; never shown to any agent | `notes:` | fact |
| **known by** | The characters who know a fact or disclosed attribute | `known_by:` | |
| **fact ref** | How a fact or disclosed attribute is named everywhere: `<entity id>.<fact id>` (`npc.odo.look`, `item.sword.price`); a standalone fact's ref is its id | `fact_ref`, `facts_by_ref` | id |
| **reveal** | The effect that makes a character know something | effect `reveal`, event `knowledge.revealed` | |
| **noun** | What an entity is called before its name is known: trader, goblin, sword | `noun:` | name |
| **handle** | How one character refers to another entity in briefings, assigned at first perception and never changed: `trader`, `goblin_2` | `resolve_handle` | id |
| **perceive** | What a character knows is in its location, with live state while visible | `perceive(state, actor, translator)` | sight |
| **known facts** | What a character has learned about things not in its location, and standalone facts | `known_facts(state, actor)` | perceive |
| **knowledge requirement** | A command requirement that the actor knows something | `knows:` | |
| **earshot** | How close a listener must be to be told something: in the same location, within a distance content writes (30 ft for `tell`) | core `within:` requirement | sight |
| **module** | One gameplay feature in one folder: its effects, commands, lint and tests | `src/tabletop_gm/modules/`, `content/modules/` | layer |
| **kernel** | The shared, feature-free machinery modules build on | | |
| **module data** | Fields and state a module declares; stored in one slot on `Entity` and `GameState`, written flat in YAML | `with_module_data`, `facts_of` | attribute |
| **manifest** | A module's name, `depends_on` and `register()`, in its `__init__.py` | `MODULE`, `ruleset.manifest.Module` | |
| **after_command hook** | Module code the engine runs inside each command's transaction, after its tree | `effects.hooks.AFTER_COMMAND` | trigger |
| **begin** | The engine call that runs the after_command hooks once on a freshly loaded world, before the first command; its events have no command id | `Engine.begin` | command |
| **requirement type** | A kind of requirement a module adds to the union, written like the built-in ones | `register_requirement` | requirement |

## Observability and the console (ADR 0039, 0040)

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **trace** | The record of one player message: its workflow, agent calls and commands, nested with timings | | event log |
| **run** | One node in a trace: `chain` (message, workflow), `llm` (agent call), `tool` (engine command) | | command |
| **observer** | The interface the pipeline and agents report to; outputs to LangSmith, trace files and a live stream | `observe/` | |
| **console** | The React app: game client plus inspector panels, live over a WebSocket (M4; ADR 0040) | | LangSmith |
| **session** | One game from `start_session` on: a random UUID id, its own `sessions/<session id>/` folder of logs | `pipeline/session.py` | save |
| **message id** | `m1`, `m2`, ... per session: names one player message; stamped on every event its handling records, and on its frames and call log lines | `Event.message`, `Session.next_message_id` | command id |
| **clock** | Where a session takes times and its id; with `core/dice.py`, the only nondeterministic code (ADR 0040) | `observe/clock.py`, `Clock` | dice |
| **event log** | A session's events, one per line, in order | `sessions/<session id>/events.jsonl` | trace file, call log |
| **inspector** | The console's drawer beside the story column: "see as", numbers, state | `console/` | story column |
| **perspective provider** | What answers `perceive`, `known_facts` and `self_knowledge`; the knowledge module registers one, and "see as" and briefings look it up | `ruleset/perspective.py`, `PERSPECTIVES` | see as |
| **see as** | The world from one character's perspective: what `perceive`, `known_facts` and `self_knowledge` return for it | `see_as` frame | sight |
| **frame** | One JSON object between the console's server and browser, in the envelope `{type, seq, message_id?, payload}` | `observe/protocol.py` | message, event |
| **envelope** | A frame's wrapping: `type`, `seq`, `message_id` and the payload; numbered only by `Fanout` | `Envelope` | frame |
| **output** | Where `Fanout` sends envelopes: the trace file, the live stream (M4), LangSmith; one that raises is switched off with an `output_failed` error | `Output`, `TraceFile` | observer |
| **run key** | Our name for a run, unique in a session (a message id, `<m>/workflow`, a call id, `<m>/call<n>`); the run id is `uuid5(session id, run key)` | `Fanout.run_id` | run id |
| **snapshot** | The full game state carried by one `command_result` frame | | save |
| **trace file** | A session's frames, one per line, opened by the console as a recording | `sessions/<session id>/trace.jsonl` | event log, call log |
| **recording** | A trace file opened in the console, read-only; shows what happened, not a re-run | | replay |
| **scrub** | Moving the console's cursor through a session's frames | | replay |
