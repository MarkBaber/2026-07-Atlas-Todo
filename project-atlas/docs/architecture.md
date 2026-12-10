# Project Atlas — Architecture

Version 0.1 · Status: approved for scaffolding · Audience: coding agents + maintainer

---

## 1. System Overview

**Purpose.** A single-user, locally-hosted "mission control" webapp for long-term personal
software projects: overviews, progress, tags/search, TODO.md ingestion, gamification,
Claude task execution from the UI, and token-credit awareness.

**Personas.**
- *The Maintainer* (primary): a technical architect juggling several multi-month projects.
  Wants glanceable state, low-friction task capture, and delegation to Claude.
- *The Coding Agent*: consumes `docs/claude.md` + `tasks.toml`; executes atomic tasks
  against this repo.

**Core workflows.**
1. Open dashboard → scan project cards (progress ring, streak, tags) → drill in.
2. Point Atlas at a repo → TODO.md is discovered, parsed, synced into tasks.
3. Select a task → "Run with Claude" → result recorded, tokens debited, events emitted.
4. Complete tasks → events fold into XP/badges/streaks.
5. Glance at token widget → decide whether to run more agent work now or after window reset.

**UX philosophy.** Premium-minimal: dark-friendly, information-dense but calm; one primary
action per view; motion only for state change (progress, badge unlock). No auth screens,
no onboarding — it opens ready.

---

## 2. Functional Requirements

| Area | Requirements |
|---|---|
| Project management | CRUD projects; status (active/paused/done); progress % (derived from tasks, manually overridable); links (repo, docs, local paths); notes. |
| Tagging + search | Free-form tags on projects and tasks; tag CRUD with merge; full-text search over titles/descriptions/notes; combined tag+text queries; <100 ms local response. |
| TODO.md ingestion | Discover TODO.md under configured roots; parse GitHub-style checklists, headings-as-groups, `@tags`, priority markers (`!`, `!!`); sync to tasks; re-sync detects add/complete/edit; conflicts surfaced, never silently overwritten. |
| Claude execution | Submit a task (with project context) to Claude; async run lifecycle (queued → running → done/failed); result stored (text/diff/plan); clarifying-question loop surfaced in UI; explicit approval required before any run that writes files. |
| Token credits | Ledger of every run's input/output tokens; rolling-window budget (configurable, default 5 h) with countdown timer to window reset; burn-rate estimate; soft warning at 80 %, hard block at 100 % (overridable). |
| Gamification | XP per completed task (weighted by priority); daily streaks; badges (first task, 10/50/200 tasks, 7/30-day streak, "delegator" = 10 Claude runs, per-project completion); achievement feed. |
| QoL dev tools | One-click open: GitHub URL, docs URL, `file://`/editor deep links; copy-path; per-project quick links list. |
| Notifications | In-app only (v1): streak-at-risk (evening, no activity), token window reset, Claude run finished, badge unlocked. Browser Notification API optional later. |

---

## 3. Non-Functional Requirements

- **Performance:** dashboard <200 ms server render; search <100 ms; Claude runs async, never block UI.
- **Reliability:** all writes transactional; event log append-only; Claude failures degrade to "failed run" record, never corrupt task state.
- **Extensibility:** new gamification rules = new pure fold functions; new task sources (e.g. GitHub Issues) = new parser implementing the same `TaskSource` protocol.
- **Modularity:** api / core / services / sim strictly layered; services never import api; frontend talks only to the contract.
- **Safety:** Claude never executes with write side-effects without explicit UI approval; sim mode is the default; API key only read when `SIM_MODE=0`.
- **Developer ergonomics:** single command run (`uvicorn`), `.env` config, SQLite file DB, no build step for frontend v1 (superseded by ADR-003: Node build stage in Docker only).
- **Testability:** every external boundary (Claude, clock, filesystem, token source) behind a protocol with a sim implementation; contract tests pin the API.

---

## 4. Architecture Diagrams (text)

### 4.1 High-level system
```
┌──────────────┐   HTTP/JSON + SSE   ┌───────────────────────────────┐
│  Frontend    │◄───────────────────►│  FastAPI backend               │
│ (HTML/JS)    │                     │  api → services → core         │
└──────────────┘                     │        │                       │
                                     │        ├─ SQLite (SQLAlchemy)  │
                                     │        ├─ Event log (table)    │
                                     │        └─ ClaudeClient ────────┼──► Anthropic API
                                     └───────────────────────────────┘        (or Sim)
                Filesystem ──► TODO.md scanner ──► parser ──► task sync
```

### 4.2 Backend layering
```
api/*            thin routers: validate (pydantic) → call service → serialize per contract
services/*       business logic; pure where possible; depend on protocols, not impls
core/*           models, db session, config, event log
sim/*            fake implementations of every external protocol (default in dev/tests)
```

### 4.3 Frontend
```
index.html shell
  └─ app.js: fetch client (contract-typed), tiny hash router, SSE subscriber
       ├─ Dashboard view  → project_card × N + token_widget
       ├─ Project view    → task list, tags, links, achievements
       └─ task_modal      → detail, transitions, "Run with Claude", clarify loop
State: single in-memory store object; server is source of truth; SSE pushes
run-status / badge / token events → targeted re-render.
```

### 4.4 Data flow — Claude task execution
```
UI "Run" → POST /api/claude/runs {task_id, mode}
  → RunOrchestrator: build context (project + task + claude.md excerpt)
  → token_tracker.precheck(estimated_cost)  ── over budget? → 429 + reset ETA
  → ClaudeClient.execute()  (sim or real)
      ├─ needs_clarification? → run status = "awaiting_input" → SSE → UI prompt → resume
      └─ result → persist RunResult → ledger.record(tokens) → events.emit(claude_run)
  → SSE run_completed → UI renders result / diff / plan
```

### 4.5 TODO.md ingestion pipeline
```
scan(TODO_SCAN_ROOTS) → candidate files (path, mtime, hash)
  changed? ──no──► skip
      │yes
  parse(text) → [TodoItem DTO]  (pure)
  diff(existing_items, parsed)  keyed by (file, heading-path, normalized-text)
      ├─ new        → create Task (source=todo_md)
      ├─ checked    → complete Task → event
      ├─ text edit  → update if unmodified locally, else Conflict record
      └─ removed    → archive Task
```

### 4.6 Token credit flow
```
every run → ledger row (ts, run_id, in_tokens, out_tokens, model)
window_usage = Σ ledger rows where ts > now − TOKEN_WINDOW_HOURS
remaining    = TOKEN_WINDOW_BUDGET − window_usage
reset_eta    = oldest-row-in-window ts + window          → countdown timer
UI widget polls /api/tokens/status (+ SSE on each debit)
```
> Note: Anthropic does not expose a live credit balance; the timer is a **local
> estimation model** over the app's own ledger. This is a deliberate design decision.

---

## 5. Technology Choices

| Layer | Choice | Rationale |
|---|---|---|
| Backend | **FastAPI** | Async (Claude runs, SSE), pydantic validation matches contract-driven approach, auto-OpenAPI cross-checkable against `contracts/openapi.yaml`. Flask rejected: weaker async/typing story. |
| DB | **SQLite** (+ FTS5) via SQLAlchemy | Single-user local app; FTS5 gives free full-text search; `DATABASE_URL` keeps Postgres migration trivial. |
| Frontend | **Svelte 5 + Vite + Tailwind/shadcn-svelte, built to static assets** (see [ADR-003](adr/003-frontend-stack.md)) | Supersedes the earlier vanilla JS / no-build decision. Node runs only in a Docker build stage; FastAPI `StaticFiles` serves `frontend/dist`. Legacy vanilla views migrate incrementally. |
| Styling | Tailwind v4 + CSS-variable design tokens (see ADR-003) | Supersedes the custom-tokens-only decision now that a build step exists. |
| Claude | `anthropic` SDK behind `ClaudeClient` protocol | Sim-swappable; model pinned via env. |
| Contract | OpenAPI 3.1 + JSON Schemas, tested with `schemathesis` | Contract-first per house style. |

---

## 6. Data Models

```
Project      id, name, slug, description, status{active,paused,done}, progress_override?,
             repo_url?, docs_url?, local_path?, created_at, updated_at
             idx: slug (unique), status

Tag          id, name (unique, lowercased), color
ProjectTag   (project_id, tag_id) PK
TaskTag      (task_id, tag_id) PK

Task         id, project_id FK, title, body?, status{todo,doing,done,archived},
             priority{low,med,high}, source{manual,todo_md}, source_ref? (file+key),
             completed_at?, created_at, updated_at
             idx: (project_id,status), source_ref

TodoFile     id, project_id FK, path (unique), content_hash, last_scanned_at
Conflict     id, task_id FK, file_text, local_text, detected_at, resolved{bool}

Event        id, ts, type{task_completed, task_created, claude_run, badge_unlocked,
             streak_day, todo_synced,...}, subject_type, subject_id, payload JSON
             append-only; idx: (type, ts)

Achievement  id, key (unique), unlocked_at, event_id FK   -- derived, rebuildable from Event
XpState      singleton: total_xp, level, current_streak, longest_streak, last_active_date
             -- cache of the event fold; can be rebuilt

ClaudeRun    id, task_id FK, status{queued,running,awaiting_input,done,failed},
             prompt_context JSON, result JSON?, error?, started_at, finished_at
TokenLedger  id, ts, run_id FK?, model, input_tokens, output_tokens, source{real,sim}
             idx: ts

UserPrefs    singleton JSON: theme, window_hours, window_budget, scan_roots, notif toggles
```

Constraints: FKs `ON DELETE CASCADE` project→task→run; `Achievement.key` unique enforces
idempotent unlocks; gamification tables are **caches** — the event log is truth.

---

## 7. API Design (summary — canonical in `contracts/openapi.yaml`)

No auth in v1 (localhost, single user); bind 127.0.0.1. Auth seam: middleware stub so a
token check can be added without route changes.

```
GET/POST        /api/projects            GET/PATCH/DELETE /api/projects/{id}
GET/POST        /api/tasks?project=&status=&tag=          PATCH /api/tasks/{id}
POST            /api/tasks/{id}/complete
GET             /api/search?q=&tags=&scope={projects,tasks,all}
GET/POST/DELETE /api/tags                POST /api/tags/{id}/merge

POST /api/todo/scan            trigger discovery+sync (or single ?path=)
GET  /api/todo/conflicts       POST /api/todo/conflicts/{id}/resolve {keep: file|local}

POST /api/claude/runs {task_id, mode: plan|execute}   → 202 {run_id}
GET  /api/claude/runs/{id}
POST /api/claude/runs/{id}/input {answer}              resume awaiting_input
POST /api/claude/runs/{id}/cancel
GET  /api/claude/suggestions?project=                  backlog-ordering suggestions

GET  /api/tokens/status        {window_usage, budget, remaining, reset_eta, burn_rate}
GET  /api/tokens/ledger?since=

GET  /api/gamification/state   xp, level, streaks
GET  /api/gamification/achievements
GET  /api/events/stream        SSE: run status, badges, token debits, sync results
```

Note: tag deletion is `DELETE /api/tags/{id}` in `contracts/openapi.yaml` (a collection-level
`DELETE /api/tags` has no target); the `DELETE` in the `/api/tags` line above means this.

Errors: RFC-7807 problem+json throughout. Over-budget Claude run → `429` with
`reset_eta`; conflict on sync → `409` with conflict ids.

---

## 8. Frontend Architecture

- **Pages:** Dashboard (`#/`), Project detail (`#/p/{slug}`), Settings (`#/settings`),
  Achievements (`#/achievements`).
- **Component hierarchy:** shell → nav + token_widget (persistent) → view →
  {project_card grid | task list + task_modal | badge grid}.
- **State:** one store object `{projects, tasks[byProject], tokens, gami, runs}`;
  mutations only via API responses/SSE; render = replace innerHTML of the affected
  component root (no virtual DOM at this scale).
- **UI modules:** project card (progress ring SVG, streak flame, tag chips), task modal
  (markdown body, transitions, Run-with-Claude panel with clarify chat), token widget
  (budget ring + countdown), badge toast.
- **Interaction flows:** optimistic complete-task (rollback on error); Run button
  disabled when `remaining < estimate` with tooltip showing reset countdown.
- **Delegation:** visual design of components handed to UI-specialist models against the
  contract; the JS store/router remains hand-owned to keep diffs minimal.

---

## 9. Gamification System

Event-sourced: `gamification.fold(events) -> {xp, level, streaks, badges}`.
Deterministic, side-effect-free, replayable (rebuild caches any time).

- **XP:** task_completed → 10/20/40 by priority; claude_run(done) → 5; todo_synced new file → 5.
- **Level:** `level = floor(sqrt(xp/100))` (smooth early progression).
- **Streaks:** any qualifying event on a calendar day (local TZ) extends streak; missed day resets; longest kept.
- **Badges (trigger = predicate over folded state):** first_blood(1 task), decathlon(10),
  half_century(50), double_century(200), week_streak(7), monk(30), delegator(10 runs),
  finisher(project 100 %), archivist(first TODO.md sync).
- **Unlock path:** service detects predicate newly-true → insert Achievement (idempotent
  on key) → emit `badge_unlocked` → SSE toast.

---

## 10. Claude Integration

- **Pipeline:** see §4.4. Context assembly = project metadata + task + relevant
  `docs/claude.md` sections + (execute mode only) file excerpts the user approves.
- **Modes:** `plan` (read-only reasoning, cheap) vs `execute` (may propose diffs; diffs
  are *returned*, applied only on explicit user approval — Atlas never writes to project
  repos itself in v1).
- **Clarifying questions:** structured `{"needs_clarification": [...]}` response schema
  (defined in claude.md) → run parks in `awaiting_input` → UI collects answers → resume.
- **Token monitoring:** precheck estimate (chars/4 heuristic + response cap) against
  remaining budget; post-run, exact usage from API response recorded in ledger.
- **Suggestions:** "what next" endpoint sends compressed backlog + recent events, asks
  Claude to rank 3 candidate tasks with one-line rationale.
- **Error handling:** SDK errors mapped to run.failed with category
  {rate_limit, overloaded, auth, bad_request, timeout}; rate_limit/overloaded → single
  retry with backoff, then fail; failures always leave the task untouched.
- **Rate-limit awareness:** serialize runs (queue depth 1 in v1); honor `retry-after`.

---

## 11. TODO.md Parsing

- **Discovery:** walk `TODO_SCAN_ROOTS` (depth-limited, `.git`/`node_modules` excluded)
  for `TODO.md` / `todo.md`; map file→project by containing `local_path`, else prompt.
- **Extraction rules:** `- [ ]`/`- [x]` items; nearest heading chain = group/labels;
  inline `@tag` → tags; trailing `!`/`!!` → med/high priority; nested items → body lines
  of parent (v1: no subtask entities).
- **Identity key:** `(path, heading-path, normalized text)` — stable across whitespace
  and checkbox toggles.
- **Sync model:** file is source of truth for *file-born* tasks; Atlas-side completion
  does **not** write back to the file in v1 (one-way sync; write-back is a roadmapped
  v2 feature behind explicit opt-in).
- **Conflict resolution:** file edit + local edit on same item → Conflict record; UI
  shows both texts; user picks; no silent merge.

---

## 12. Deployment Plan

- **Local dev:** `python -m venv && pip install -r requirements.txt && uvicorn backend.main:app --reload` with `SIM_MODE=1`. SQLite file in repo-adjacent data dir.
- **Docker (optional):** single image (python-slim, uvicorn), volume for DB + scan roots; `docker-compose.yml` deferred to Phase 4.
- **Env vars:** as in `.env.example`; config only via `core/config.py`.
- **Build pipeline:** none for frontend v1; CI = `pytest` (unit + contract + sim suites) and `schemathesis` against a sim-mode server.
- **Cloud (future):** would require auth layer (seam exists), Postgres swap via `DATABASE_URL`, secret manager for API key, and per-user token ledgers. Explicitly out of scope for v1.

---

## 13. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Token timer is an estimate, not a real balance — user trusts a wrong number | Label widget "estimated"; conservative default budget; manual budget/ledger correction in Settings. |
| Claude executes something destructive | v1 never writes files; diffs require approval; sim mode default; execute mode needs per-run confirmation. |
| TODO.md sync corrupts hand-written files | One-way sync in v1 (Atlas never writes the file). |
| Parser identity keys drift on rewording → duplicate tasks | Conflict/archive path instead of delete; fuzzy-match assist flagged for user confirmation (v2). |
| Agentic implementation sprawl | Contract-first: openapi.yaml + schemas are the fence; tasks.toml atomic tasks; contract tests fail on drift. |
| Gamification cache diverges from events | Caches rebuildable by replay; `rebuild` admin endpoint; fold is pure & unit-tested. |
| SSE flakiness on mobile browsers | Poll fallback (10 s) when EventSource errors. |
| UX risk: gamification feels gimmicky | All gamification UI behind a prefs toggle. |

---

## 14. Implementation Roadmap

See `docs/roadmap.md` for phases/milestones. Strategy in one line: **contracts → sim
implementations → tests green in sim mode → real integrations last**. Coding agents
start at `docs/claude.md`, pick tasks from `tasks.toml` (mirrored in `docs/todo.md`),
one atomic task per run, minimal diffs, tests before merge.
