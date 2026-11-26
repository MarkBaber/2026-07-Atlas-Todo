# Project Atlas — Roadmap

Strategy: **contracts → sim implementations → tests green in SIM_MODE → real integrations last.**
Task ids reference `tasks.toml` / `docs/todo.md`.

| Phase | Milestone (exit criterion) | Tasks | Depends on |
|---|---|---|---|
| 0 Contracts | `openapi.yaml` + schemas complete; contract tests can run (all failing is fine) | A-01…A-05 | — |
| 1 Backend core | CRUD + search + events pass contract tests in sim mode | BE-01…BE-10 | Phase 0 |
| 2 TODO ingestion | Fixture TODO.md round-trips to tasks; conflicts surfaced | TD-01…TD-05 | BE-03, BE-04 |
| 3 Claude + tokens | Full run lifecycle + budget gating works with sim client only | CL-01…CL-07, TK-01…TK-03 | Phase 1 |
| 4 Gamification | Fold deterministic; badges unlock idempotently; rebuild proven | GM-01…GM-05 | BE-04 |
| 5 Frontend | All views wired against sim backend; design pass applied as isolated diff | FE-01…FE-08 | Phases 1–4 APIs |
| 6 Hardening | E2E sim test green; contract fuzz in CI; Docker opt-in | IN-01…IN-05 | All |

Notes
- CL-06 (real Anthropic client) is the **only** task requiring an API key; it lands last
  in Phase 3 and its live test is skipped by default.
- Phases 2–4 are parallelizable after Phase 1; frontend tasks may start per-endpoint as
  each API lands.
- Agent handoff: read `docs/claude.md`, pick the lowest-id unblocked task in the current
  phase, one task per run, minimal diff, tests included, update both backlog files.

## Simulation-first testing strategy

1. Unit: pure functions (parser, fold, window math) — no I/O.
2. Contract: schemathesis + explicit tests vs `contracts/openapi.yaml`, server in SIM_MODE.
3. Sim workflow: `tests/sim/` end-to-end scenarios with sim Claude client + sim token source.
4. Live (`@live`, skipped): single smoke test of the real client, run manually.
