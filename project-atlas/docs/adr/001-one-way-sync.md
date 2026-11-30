# ADR-001: One-way TODO.md sync in v1

Status: Accepted · Date: 2026-11-27 · Task: A-04

## Context

Atlas ingests `TODO.md` files from the maintainer's own repositories (architecture.md
§2, §4.5, §11). Those files are hand-written, version-controlled and are the maintainer's
primary capture surface, so they predate Atlas and must outlive it.

Constraints that bear on the decision:

- **Identity is fragile.** A task is keyed by `(path, heading-path, normalized text)`
  (architecture.md §11). Rewording an item changes its key, so Atlas can mistake an edit
  for a removal plus an addition (architecture.md §13, "identity keys drift").
- **Conflicts must be visible.** A file edit and a local edit to the same item produce a
  `Conflict` record; there is no silent merge (architecture.md §11).
- **Atlas must not write to user repositories in v1.** Claude diffs are proposals applied
  only on explicit approval, and agents must never rewrite user TODO.md files
  (architecture.md §10; claude.md §1.6, §8).
- **Corruption is the top sync risk.** The architecture risk register names "TODO.md sync
  corrupts hand-written files" and mitigates it with one-way sync (architecture.md §13).
- Sync must stay testable in `SIM_MODE=1` behind the filesystem protocol (claude.md §1.3).

## Decision

In v1, TODO.md sync is **one-way: file to Atlas**.

1. For file-born tasks (`source = todo_md`), the file is the source of truth. Atlas
   creates, completes, updates and archives tasks to follow the file (architecture.md
   §4.5).
2. Atlas **never writes to a TODO.md file**. Completing a task in the Atlas UI changes
   Atlas state and emits events only; the checkbox in the file is untouched.
3. When a file edit and a local edit collide, Atlas records a `Conflict` and the user
   chooses `keep: file | local` through `/api/todo/conflicts/{id}/resolve`. Choosing
   `local` keeps the Atlas-side text; it does not write it back to the file.
4. A removed item is archived, not deleted, so history and events survive.

## Consequences

Positive:

- Hand-written files cannot be corrupted, reordered or reformatted by Atlas.
- The sync path is a pure `parse -> diff -> task ops` pipeline with no file-locking,
  atomic-write or concurrent-editor concerns, and is fully testable with sim fixtures.
- It is consistent with Atlas's v1 safety posture of no functional writes to project
  repositories.

Negative:

- **State can diverge.** A task completed in Atlas stays unchecked in the file. On the
  next scan the file wins for file-born tasks, so the item may be reopened. The UI must
  make this visible rather than hide it.
- The maintainer must tick the checkbox in the file for a completion to be durable.
- Local edits to file-born tasks are only retained through conflict resolution and are
  not visible in the file.

Follow-on obligations:

- TD-03 and TD-04 implement the diff and conflict behaviour above.
- No v1 code path may open a TODO.md file for writing. Any such path is a violation of
  this ADR.

## v2 write-back conditions

Write-back is a roadmapped v2 feature (architecture.md §11; IN-05). It may be
introduced only through a **new ADR that supersedes this one** and takes effect when a
human merges it. That ADR must show that all of the following hold:

1. **Explicit opt-in.** Write-back is off by default and enabled per project (or per
   file) by the maintainer, never implicitly.
2. **Stable identity.** Item matching survives rewording, using the fuzzy-match assist
   with user confirmation noted in architecture.md §13, so a write cannot hit the wrong
   line.
3. **Conflict handling proven.** Conflict detection and resolution (TD-04) are shipped
   and tested, and write-back refuses to run while an item has an unresolved `Conflict`.
4. **Safe writes.** Writes are atomic, are guarded by the `content_hash` recorded at
   scan time (abort if the file changed), modify only the checkbox of the matched item
   and leave all other bytes unchanged.
5. **Approval and reversibility.** Each write is user-approved or covered by the
   opt-in, is recorded as an event, and can be undone (for example from a pre-write
   backup or the repository's own version control).
6. **Sim coverage.** The writer sits behind the filesystem protocol with a sim
   implementation, so it is testable with `SIM_MODE=1` and needs no real repository.
