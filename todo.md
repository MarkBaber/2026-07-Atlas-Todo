# Project Atlas — Backlog (human mirror of tasks.toml)

Conventions: `!!` high, `!` medium · `[design]` docs/contract only · `[sim]` must pass with SIM_MODE=1.
One checkbox = one atomic agent task. Phases per docs/roadmap.md.

## Phase 0 — Contracts & Foundations (architecture tasks)

- [ ] A-01 !! [design] Populate `contracts/schemas/*.json` (project, task, event, token_ledger, achievement) from architecture.md §6
- [ ] A-02 !! [design] Populate `contracts/openapi.yaml` with all endpoints in architecture.md §7, referencing the schemas
- [ ] A-03 ! [design] Define the ClaudeRun result JSON schema (claude.md §4) as `contracts/schemas/claude_run_result.json`
- [ ] A-04 [design] Write ADR-001: one-way TODO.md sync in v1 (docs/adr/001-one-way-sync.md)
- [ ] A-05 [design] Define SSE event catalogue (names + payloads) as `contracts/sse-events.md`

## Phase 1 — Backend core

- [ ] BE-01 !! [sim] Implement `core/config.py` (pydantic-settings, all .env.example keys, SIM_MODE default 1) + unit tests
- [ ] BE-02 !! [sim] Implement `core/database.py` (engine/session factory, SQLite, create_all bootstrap) + tests
- [ ] BE-03 !! [sim] Implement `core/models.py` per architecture.md §6 (all entities, FKs, indexes) + tests
- [ ] BE-04 !! [sim] Implement `core/events.py` append-only event log (emit, query by type/ts) + tests
- [ ] BE-05 ! [sim] Implement `backend/main.py` app factory: routers mounted, problem+json error handler, SSE endpoint stub
- [ ] BE-06 ! [sim] Implement `/api/projects` CRUD conforming to contract + contract tests
- [ ] BE-07 ! [sim] Implement `/api/tasks` CRUD + `/complete` (emits task_completed event) + contract tests
- [ ] BE-08 [sim] Implement `/api/tags` CRUD + merge + contract tests
- [ ] BE-09 [sim] Implement FTS5 search service + `/api/search` + tests (text, tags, combined)
- [ ] BE-10 [sim] Implement derived project progress (done/total tasks, override honored) + tests

## Phase 2 — TODO.md ingestion

- [ ] TD-01 !! [sim] Implement pure parser: markdown → TodoItem DTOs (checkboxes, heading chain, @tags, !/!! priority) + fixture-based tests
- [ ] TD-02 ! [sim] Implement discovery walker (scan roots, exclusions, hash change detection) against a temp-dir fixture + tests
- [ ] TD-03 ! [sim] Implement sync diff engine (new/checked/edited/removed → task ops, identity key per architecture.md §11) + tests
- [ ] TD-04 [sim] Implement conflict detection + `/api/todo/conflicts` (+resolve) + tests
- [ ] TD-05 [sim] Implement `/api/todo/scan` endpoint wiring discovery→parse→sync, emitting todo_synced events + contract tests

## Phase 3 — Claude integration & token credits

- [ ] CL-01 !! [sim] Define `ClaudeClient` protocol in `services/claude_client.py` (execute, modes, structured result per claude.md §4)
- [x] CL-02 !! [sim] Implement `sim/sim_claude_client.py` (fixture-driven responses, configurable latency/errors/tokens) + tests
- [x] CL-03 ! [sim] Implement run orchestrator: lifecycle queued→running→awaiting_input→done/failed, persistence, events + tests
- [x] CL-04 ! [sim] Implement `/api/claude/runs` endpoints (submit 202, get, input-resume, cancel) + contract tests
- [ ] TK-01 !! [sim] Implement token ledger service (record, window aggregation, remaining, reset_eta, burn rate) + property tests on window math
- [ ] TK-02 ! [sim] Implement `/api/tokens/status` + `/ledger` + contract tests
- [x] TK-03 ! [sim] Wire budget precheck into orchestrator (80 % warn event, 100 % block → 429 with reset_eta) + tests
- [ ] CL-05 [sim] Implement `sim/sim_token_source.py` background usage generator for dev UI
- [ ] CL-06 Implement real Anthropic client behind protocol (SIM_MODE=0 only; retry-once policy; error categories) — integration test marked `@live`, skipped by default
- [x] CL-07 [sim] Implement `/api/claude/suggestions` (compressed backlog → ranked 3 with rationale; sim fixture)

## Phase 4 — Gamification

- [ ] GM-01 !! [sim] Implement pure fold: events → {xp, level, streak, longest, badge predicates} per architecture.md §9 + exhaustive unit tests
- [ ] GM-02 ! [sim] Implement idempotent badge unlock (Achievement insert on key, badge_unlocked event) + tests
- [ ] GM-03 [sim] Implement `/api/gamification/state` + `/achievements` + contract tests
- [ ] GM-04 [sim] Implement cache rebuild-from-events admin path + test proving fold determinism
- [x] GM-05 [sim] Implement streak-at-risk detection (pure function of events + clock protocol) + tests

## Phase 5 — Frontend

- [ ] FE-01 !! Implement app.js store + hash router + contract-typed fetch client (no UI polish)
- [ ] FE-02 ! Implement SSE subscriber with 10 s poll fallback
- [ ] FE-03 ! Wire dashboard: project cards from `/api/projects` (+progress, tags) using placeholder styling
- [x] FE-04 Wire task list + task modal (view, complete, run-with-Claude incl. clarify loop UI)
- [ ] FE-05 Wire token widget (status poll + SSE debits, countdown, warn/block states)
- [ ] FE-06 Wire achievements page + badge unlock toast
- [x] FE-07 [design] (withdrawn: superseded by ADR-003) Produce component design brief (tokens, states, copy) for hand-off to UI-specialist model; apply returned CSS as an isolated diff
- [x] FE-09 [design] ADR-003: frontend stack for the modern homepage (framework, build step, design system); supersedes FE-07
- [x] FE-10 App catalogue metadata: synopsis, core features, image per app (contract plus backend)
- [x] FE-11 Modern homepage: app catalogue cards, search/filter, health at a glance, dark/light theme
- [x] BE-11 [sim] Prefs (GET/PATCH /api/prefs) and ledger-correction endpoints: contract plus backend (unblocks FE-08, IN-04)
- [x] FE-08 Implement settings page (scan roots, window budget/hours, gamification toggle, ledger correction)

## Phase 6 — Integration, deploy, hardening

- [x] IN-01 !! [sim] End-to-end sim test: scan fixture TODO.md → tasks appear → complete one → XP/badge → run sim Claude task → ledger debited
- [ ] IN-02 ! Add schemathesis contract-fuzz run to CI script against sim-mode server
- [ ] IN-03 Dockerfile + volume layout (opt-in), README run instructions
- [x] IN-04 In-app notifications (streak-at-risk, reset, run finished, badge) via SSE + prefs toggles
- [ ] IN-05 [design] Write v2 candidates ADR: TODO.md write-back, subtasks, GitHub Issues source, multi-user/auth
- [x] IN-06 [sim] Wire the notifications broker into /api/events/stream and the event producers (follow-up to IN-04)
