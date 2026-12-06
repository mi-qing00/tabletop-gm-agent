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
| **resolution** | The record of one procedure run: rolls, verdict, margin, effects, health before and after. Formerly *Outcome* | `Resolution`; events `resolution`, `resolution_settled` | command result |
| **verdict** | `success` or `failure`. Formerly the `outcome` field | `Verdict` | |
| **critical** | A natural 20 or 1 on an attack or check | `critical` | |
| **margin** | How far a roll beat or missed its difficulty, as a label | range set `margin` | |
| **blow** | How hard a hit landed, as a label | range set `blow` | |
| **refusal** | Why a command did not happen, with a reason code; nothing changes | `Refusal` | |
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
| **turn loop** | Asks whose turn it is, asks that character's controller, has the engine run the choice; ends a turn when nothing is chosen or it is refused | `pipeline/loop.run` | |
| **pipeline** | The top layer: runs the turn loop and asks controllers (M4) | `pipeline/` | engine |
| **replay** | Re-running with recorded dice | `Dice(replay=...)` | |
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
| **reaction** | A GM character's turn caused by a trigger; in `player_led` order it follows the players' turns, one per character per round | `Reaction`, `TurnOrder.reactions` | routine |
| **join_combat** | The response that puts a character in a fight that is on or starting, wherever it stands | `reacts_to: {harmful_in_view: join_combat}` | join distance |
| **scripted reaction** | A trigger mapped directly to a command, with no model | `reacts_to: {item_taken: refuse}` | agent reaction |
| **agent reaction** | A trigger answered by a model choosing from a pre-checked menu, in its own call (M3) | `reacts_to: {addressed: agent}` | |
| **routine** | A standing order the engine carries out with no decision: `follow`, `stay`, `guard` (after M3) | `follows` relation | behaviour |

## Agents (M3)

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **agent** | A model role with its own prompt: interpreter, adjudicator, narrator, GM character | `agents/` | behaviour |
| **intent** | What the interpreter reads the player as wanting | | move |
| **briefing** | What an agent is told about the state for one call. Formerly "context per agent" | | command context |
