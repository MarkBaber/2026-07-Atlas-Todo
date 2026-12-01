# ADR-002: v2 candidates

Status: proposed · Supersedes: none · Related: [ADR-001](001-one-way-sync.md) (one-way TODO.md sync, accepted), `docs/architecture.md` §7, §11, §12

## Context

v1 deliberately fences scope (`docs/architecture.md`): TODO.md sync is one-way, nested
checklist items are body text rather than entities, TODO.md is the only task source besides
manual entry, and there is no auth (localhost, single user, `127.0.0.1` bind). Each fence is
mentioned in the architecture as "deferred to v2" without a record of when to lift it or how.
This ADR lists the four candidates, the condition that should trigger work on each, and a
rough design sketch. It commits to none of them: each candidate needs its own accepted ADR
and approved tasks before implementation.

Constraints that apply to every candidate: `contracts/` is law (any API change is a separate,
approved contract task), sim implementations ship with every new external boundary, and
nothing may write to user repositories or files without explicit opt-in.

## Decision

Record the four candidates below as the only sanctioned v2 directions. Do not start any of
them until its trigger condition is met and a candidate-specific ADR is accepted (for write-back, an
ADR that supersedes ADR-001).

### 1. TODO.md write-back

**Trigger condition.** The Maintainer repeatedly completes file-born tasks in Atlas and then
hand-edits the same checkbox in TODO.md (observed on more than a handful of occasions), and
v1 sync has run without data-corrupting conflicts for a sustained period.

**Design sketch.** ADR-001 forbids any v1 write to TODO.md and allows write-back only
through a new ADR that supersedes ADR-001 and shows all six of its "v2 write-back
conditions". The write-back ADR must therefore be a superseding ADR, not a standalone
candidate ADR, and this sketch is organised around those six conditions:
- **Explicit opt-in.** A `UserPrefs` flag (`todo_write_back`) enabled per project (or per
  file), off by default, never implied.
- **Stable identity.** The exact key `(path, heading-path, normalized text)` is not enough,
  because rewording changes it (ADR-001; architecture §13). Before writing, match the item
  with the fuzzy-match assist (similarity on text within the same heading path) and require
  user confirmation of the matched line when the exact key does not hit, so a write cannot
  land on the wrong line.
- **Conflicts.** Depends on TD-04 (conflict detection and resolution) being shipped and
  tested. The writer refuses to run for any item with an unresolved `Conflict`. A
  `content_hash` mismatch at write time aborts and records a new Conflict.
- **Safe writes.** A `TodoWriter` protocol next to the filesystem scanner protocol: re-read
  the file, verify `content_hash` matches the last scan, toggle only the checkbox of the
  matched line (no text rewriting or reordering; all other bytes unchanged), write atomically
  (temp file + rename), then re-scan so hash and task state agree.
- **Approval and reversibility.** Each write is either approved in the UI (diff preview, as
  for Claude diffs) or covered by the opt-in, and is recorded as an event. Writes are
  undoable: take a pre-write backup copy (for example `TODO.md.atlas-bak`, one per write)
  or rely on the repository's version control, and offer an undo action that restores it
  only if the file still matches the post-write hash.
- **Sim coverage.** A sim `TodoWriter` operating on in-memory files, so the behaviour is
  testable with `SIM_MODE=1` and needs no real repository.

### 2. Subtasks

**Trigger condition.** Nested checklist items in real TODO.md files carry independently
trackable work (the Maintainer wants progress, completion or XP per nested item), or
parent-body rendering of nested items is no longer sufficient.

**Design sketch.**
- Add `Task.parent_id` (nullable self-FK, `ON DELETE CASCADE`), one level of nesting only.
- The parser emits nested items as child `TodoItem`s; the identity key extends with the parent
  key, preserving stability for existing top-level tasks.
- Parent progress and completion derive from children; completing the last child does not
  auto-complete the parent without a prefs toggle.
- Gamification folds count leaf tasks only, to avoid double XP; fold remains pure.
- Needs a migration (additive column) and a contract change for task payloads.

### 3. GitHub Issues source

**Trigger condition.** A project's real backlog lives in GitHub Issues rather than TODO.md,
or the Maintainer maintains the same list in both places.

**Design sketch.**
- A new parser implementing the existing `TaskSource` protocol (architecture §3); no change
  to the sync diff logic beyond a new `source` enum value (`github_issue`) and
  `source_ref` of `owner/repo#number`.
- Read-only import first: issue state `closed` maps to `done`, labels map to tags,
  assignees and milestones are ignored.
- A `GitHubClient` protocol with a sim implementation backed by fixtures; the real client is
  used only when `SIM_MODE=0`. This is the first non-Anthropic network call and therefore
  needs an explicit amendment to the network-call safety rule in `docs/claude.md` §8.
- Token for GitHub is read from `.env` only, never persisted; polling on manual scan, no
  background daemon.
- Write-back to issues (closing from Atlas) is a further, separate decision.

### 4. Auth and multi-user

**Trigger condition.** Atlas must be reachable beyond `127.0.0.1` (shared host, container
exposed on a network, or a second person using it), or the Cloud deployment note in
architecture §12 is taken up.

**Design sketch.**
- Fill the existing middleware stub with a bearer-token check; routes are unchanged, which
  keeps the contract stable apart from adding a `securityScheme` and `401` responses.
- Stage 1 (shared host, single user): one static token from `.env`, SSE authenticated via
  cookie or query token.
- Stage 2 (true multi-user): add `User` and `owner_id` on projects; scope all queries,
  per-user `TokenLedger` and `UserPrefs`; gamification folds filter events by owner;
  move to Postgres via `DATABASE_URL` and a secret manager for API keys.
- Stage 2 is a large change and must be split into its own series of ADRs.

## Consequences

- The v1 fences stay in force; no v2 behaviour may be added by an unrelated task.
- Each candidate has a recorded trigger, so deferral is a conscious state rather than drift.
- Candidates touch different layers (writer protocol, schema, source protocol, middleware) and
  are independent; ordering is by trigger, not by dependency.
- Accepting this ADR changes no code, contract or schema.
