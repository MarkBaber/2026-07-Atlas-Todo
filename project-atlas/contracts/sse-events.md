# SSE event catalogue

Canonical list of Server-Sent Events emitted by `GET /api/events/stream`
(`docs/architecture.md` §7). Part of the contract: the backend emits exactly these
events and the frontend subscribes to exactly these events. Adding, renaming or
changing a payload is a separate, explicitly-approved task.

## 1. Stream conventions

- Media type `text/event-stream`; one stream per browser tab, no auth in v1.
- Each message sets `event:` to one of the names below and `data:` to a single-line
  JSON object (the payload). No other event names are emitted; lines starting with `:`
  are comments and carry no meaning.
- Every payload contains `ts`: the UTC ISO 8601 time the event was emitted.
- Field types: `int`, `string`, `bool`, `datetime` (UTC ISO 8601 string), `object`,
  `T[]` for arrays; a trailing `?` marks a field that may be omitted.
- Events are notifications of state that is already persisted; the server stays the
  source of truth. The stream does not replay missed events: on reconnect (or while
  `EventSource` is erroring and the client polls every 10 s) the client refetches the
  REST resources.
- Event names are `snake_case`. Where a name matches an `Event.type` in the event log
  (`badge_unlocked`, `todo_synced`) it carries the same meaning.

## 2. Event index

| Event | Emitted when | Architecture reference |
|---|---|---|
| `run_status` | A Claude run enters `queued`, `running` or `awaiting_input` | §4.4, §4.3 |
| `run_completed` | A Claude run reaches `done` or `failed` | §4.4 |
| `token_debit` | A ledger row is recorded for a run | §4.6 |
| `token_window_reset` | The rolling token window resets | §2 Notifications |
| `badge_unlocked` | A newly true badge predicate inserts an Achievement | §9 |
| `todo_synced` | A TODO.md scan/sync finishes | §4.5 |
| `streak_at_risk` | Evening, no qualifying activity today, streak would break | §2 Notifications |

## 3. Events

### `run_status`

Non-terminal run lifecycle transition (`queued -> running -> awaiting_input -> running`).
When `status` is `awaiting_input` the UI shows the clarifying-question prompt and
answers via `POST /api/claude/runs/{id}/input`.

| Field | Type | Notes |
|---|---|---|
| `run_id` | int | ClaudeRun id |
| `task_id` | int | Task the run belongs to |
| `status` | string | `queued` \| `running` \| `awaiting_input` |
| `questions` | object[]? | Present only when `status` is `awaiting_input`; each `{id: string, question: string, options?: string[]}` (the `needs_clarification` structure from `docs/claude.md` §4) |
| `ts` | datetime | |

### `run_completed`

Terminal run outcome. The UI then fetches `GET /api/claude/runs/{id}` to render the
result, diff or plan.

| Field | Type | Notes |
|---|---|---|
| `run_id` | int | ClaudeRun id |
| `task_id` | int | Task the run belongs to |
| `status` | string | `done` \| `failed` |
| `mode` | string | `plan` \| `execute` |
| `error_category` | string? | Present only when `status` is `failed`: `rate_limit` \| `overloaded` \| `auth` \| `bad_request` \| `timeout` |
| `ts` | datetime | |

### `token_debit`

Emitted on every ledger write so the token widget updates without polling. Values
are the local estimation model of `GET /api/tokens/status`, not a real balance.

| Field | Type | Notes |
|---|---|---|
| `ledger_id` | int | TokenLedger id |
| `run_id` | int? | Run that incurred the debit, if any |
| `model` | string | Model that produced the usage |
| `input_tokens` | int | |
| `output_tokens` | int | |
| `source` | string | `real` \| `sim` |
| `window_usage` | int | Tokens used in the current window after this debit |
| `remaining` | int | `TOKEN_WINDOW_BUDGET - window_usage` |
| `reset_eta` | datetime | When the window resets |
| `ts` | datetime | |

### `token_window_reset`

| Field | Type | Notes |
|---|---|---|
| `window_hours` | int | Configured window length |
| `budget` | int | Budget available after the reset |
| `ts` | datetime | |

### `badge_unlocked`

Drives the badge toast and the in-app notification.

| Field | Type | Notes |
|---|---|---|
| `achievement_id` | int | Achievement id |
| `key` | string | `first_blood` \| `decathlon` \| `half_century` \| `double_century` \| `week_streak` \| `monk` \| `delegator` \| `finisher` \| `archivist` |
| `unlocked_at` | datetime | |
| `ts` | datetime | |

### `todo_synced`

Result of a scan/sync (`POST /api/todo/scan`). Conflicts are reported by id and are
resolved via `POST /api/todo/conflicts/{id}/resolve`.

| Field | Type | Notes |
|---|---|---|
| `project_id` | int? | Project the file maps to, if mapped |
| `path` | string | TODO.md path that was synced |
| `created` | int | Tasks created |
| `completed` | int | Tasks completed from checked items |
| `updated` | int | Tasks updated from text edits |
| `archived` | int | Tasks archived because the item was removed |
| `conflict_ids` | int[] | Conflict records raised; empty when none |
| `ts` | datetime | |

### `streak_at_risk`

| Field | Type | Notes |
|---|---|---|
| `current_streak` | int | Streak length in days that would be lost |
| `date` | string | Local calendar date (`YYYY-MM-DD`) at risk |
| `ts` | datetime | |
