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
