# 0036. The agent call log and replay

- Status: accepted
- Date: 2026-12-06

## Context

The engine is deterministic and its event log replays exactly (ADR 0005, ADR 0006). Model replies
are not deterministic, so a session that went wrong cannot be reproduced unless the replies are
kept. Model calls are not events: an event is one logged change in the game state (ADR 0030).

## Decision

- Every model call is written to a **call log**, separate from the event log, one JSON line per
  call: call id, message id, role, prompt version, provider and model, briefing hash, the reply,
  validation result, attempts, latency and token counts.
- Each call links to the player message it served and to the ids of the commands it led to;
  events already carry their command ids, so the two logs join on those.
- **Replay** runs a session from its messages with a `RecordedModel` that returns the logged
  replies in order instead of calling a provider. With the same seed, the result is identical.
  A replay whose prompts differ from the recording (a changed briefing hash) reports it, which is
  how a prompt change shows up in a regression test.
- Tests and CI never call a real provider; they use scripted or recorded replies.

## Consequences

- Any session can be reproduced exactly, and bugs found in play become tests.
- The call log is also the raw data for evaluation and for latency and cost reports (M5).
- Logs grow with each call; at our scale this is acceptable.
