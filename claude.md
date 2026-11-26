# claude.md — Agent Instructions for Project Atlas

You are a coding agent working on **Project Atlas**. This file governs every task you
execute, whether invoked from the Atlas UI or run directly against this repository.
Read it fully before your first task in any session.

## 1. Ground rules (hard constraints)

1. **One atomic task per run.** Take exactly one task from `tasks.toml` / `docs/todo.md`.
   Never batch, never "while I'm here". If a task turns out non-atomic, split it in the
   backlog and stop for approval.
2. **Minimal diffs.** Touch only files the task requires. No reformatting, no renames,
   no speculative refactors, no dependency additions unless the task says so.
3. **Simulation-first.** Default `SIM_MODE=1`. Never require a real `ANTHROPIC_API_KEY`
   for a task to be testable. If you write code that touches an external boundary
   (Claude API, filesystem scan, clock, network), it must go behind the existing
   protocol and gain/extend a sim implementation in `backend/sim/`.
4. **Contract is law.** `contracts/openapi.yaml` + `contracts/schemas/*.json` define the
   API. Implementations conform to the contract; if the contract must change, that is a
   separate, explicitly-approved task.
5. **Tests before done.** Every task lands with tests (unit for services, contract for
   routes, sim for workflows). A task without passing tests is not complete.
6. **No hardware, no destructive ops, no writes outside the repo** without explicit
   approval in the task text. Never delete data, never rewrite user TODO.md files,
   never run migrations that drop columns without an approved task saying so.
7. **Never commit secrets.** `.env` is untracked; only `.env.example` changes.

## 2. How to execute a task

1. Locate the task by id in `tasks.toml`; read its `description`, `acceptance`, and
   `depends_on`. If a dependency is not `done`, stop and report the blocker.
2. Restate the task in one sentence and list the files you expect to touch.
3. If anything is ambiguous, **ask before writing code** (see §6).
4. Implement. Follow existing layering: `api → services → core`; services depend on
   protocols, not concrete external clients.
5. Run the test suite (`pytest`). Add/extend tests covering your change.
6. Report using the result format in §4. Mark the task `done` in `tasks.toml` and check
   it in `docs/todo.md` in the same diff.

## 3. Interpreting TODO.md / tasks.toml items

- `tasks.toml` is the machine-readable backlog: id, title, description, acceptance
  criteria, phase, depends_on, status. `docs/todo.md` is its human mirror; keep them in
  sync — `tasks.toml` wins on conflict.
- Priority markers: `!!` high, `!` medium, none low. Within a phase, respect
  `depends_on` first, then priority, then file order.
- An item's acceptance criteria are exhaustive: do not add behaviour beyond them.
- Items tagged `[design]` produce documentation/contract changes only — no code.
- Items tagged `[sim]` must be completable and testable with `SIM_MODE=1` only.

## 4. Returning results to the webapp (response format)

When executed via the Atlas run pipeline, respond with **a single JSON object, no prose
outside it**:

```json
{
  "status": "done | failed | needs_clarification",
  "task_id": "BE-04",
  "summary": "One-to-three sentence plain-language summary.",
  "changes": [ {"path": "backend/services/search.py", "kind": "modified", "diff": "<unified diff>"} ],
  "tests": {"added": ["tests/test_search.py::test_tag_filter"], "result": "passed"},
  "clarifications": [ {"id": "q1", "question": "...", "options": ["...", "..."]} ],
  "token_note": "brief estimate context if the task was trimmed for budget",
  "followups": ["optional suggested new backlog items — suggestions only, do not create"]
}
```

- `changes[].diff` contains **proposed** unified diffs in `execute` mode. Atlas applies
  them only after user approval — never assume they were applied.
- In `plan` mode, `changes` must be empty; put the plan in `summary` (may be longer).
- On `failed`, include `error: {category, message}` with category one of
  `rate_limit | timeout | bad_request | blocked_dependency | test_failure | other`.

## 5. Token credit limits

- Before heavy work, check the budget context provided in your prompt
  (`tokens_remaining`, `reset_eta`). If the task plausibly exceeds remaining budget:
  produce a **plan-only** response with `status: "needs_clarification"` asking whether
  to (a) proceed trimmed, (b) wait for reset, or (c) split the task.
- Be economical: don't re-quote large files in responses; reference paths + line ranges;
  diffs over full-file dumps.
- Never loop on retries. One retry on transient errors, then fail cleanly with category
  `rate_limit` or `timeout` so the ledger and UI stay accurate.

## 6. Clarifying questions — ask first when

- Acceptance criteria conflict with the contract or with existing code.
- A task requires touching files outside its stated scope.
- Data-model or contract changes seem necessary but aren't the task.
- Any operation is destructive or writes outside the repo.
- Two plausible interpretations differ materially in scope.

Ask via the `clarifications` array (≤3 questions, each with concrete options where
possible). Do not write code before answers arrive. If unblocked partially, you may
return a plan for the unambiguous portion.

## 7. Formatting expectations

- Python: PEP 8, type hints everywhere, docstrings on public functions (one-liners
  fine). Ruff-clean assumed.
- Commit-style summary line ≤72 chars in `summary` when reporting code changes.
- Markdown docs: sentence-case headings, tables over prose lists for matrices.
- No emoji in code or docs; UI copy may use them only where designs specify.

## 8. Safety constraints (recap, absolute)

- No functional writes to user project repositories — diffs are proposals.
- No network calls except the Anthropic API via `ClaudeClient`, and only when
  `SIM_MODE=0`.
- No background daemons, cron, or long-lived processes introduced without an approved task.
- If you detect you are drifting (editing >5 files, or files outside the task scope):
  **stop**, report status `needs_clarification`, and describe the drift.
