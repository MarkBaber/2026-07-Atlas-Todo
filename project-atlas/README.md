# Project Atlas (stub)

Premium webapp for tracking long-term personal software projects: progress, tags/search,
TODO.md ingestion, gamification, Claude task execution, and token-credit awareness.

**Status:** architecture + scaffolding only. No functional code.

- Architecture: `docs/architecture.md`
- Agent instructions: `docs/claude.md`
- Backlog: `docs/todo.md` (mirrored in `tasks.toml` for agentic execution)
- Roadmap: `docs/roadmap.md`
- API contract: `contracts/openapi.yaml`

Simulation-first: everything runs with `SIM_MODE=1` (no API key, no spend) before any
real integration is enabled.

## Production

ATLAS runs on homeos as a homelab app (`catana/homelab`, "Add an app"):

- `Dockerfile` builds the image (uid 10001, `HEALTHCHECK` on `/api/apps`, uvicorn on
  `127.0.0.1:8100`); `deploy/compose.yaml` runs it with host networking, the homelab
  inventory mounted read-only at `/srv/homelab`, and state in `/srv/appdata/atlas/data`.
- The root `.gitlab-ci.yml` includes `ci/deploy.gitlab-ci.yml`, so main pipelines carry
  `hl:deploy`, `hl:rollback`, `hl:backup` and `hl:logs`.
- Operator steps (not in this repo): the `[apps.atlas]` entry in homelab's `apps.toml`
  and `GITLAB_TOKEN` in `/srv/appdata/atlas/.env` on homeos (secrets never go in git).
