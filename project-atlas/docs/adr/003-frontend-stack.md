# ADR-003: Frontend stack for the modern homepage

Status: Accepted · Date: 2026-12-10 · Task: FE-09 · Supersedes: the "Vanilla HTML/JS, no build step" and "Custom design tokens" decisions in `docs/architecture.md` §5 (and the "no build step" notes in §2/§8/§11), and task FE-07 · Related: FE-10, FE-11

## Context

The homepage must look and behave like a professional application (card catalogue, drawer, popovers, toasts, search/filter, theme toggle). The operator approved any framework that achieves this. `architecture.md` fixed vanilla JS with no build step and delegated visual design to UI-specialist models (FE-07); that does not scale to accessible popovers, drawers and focus management without re-implementing a component library by hand. Constraints: one container, read-only root filesystem, built by `docker compose build` on homeos, FastAPI serves static files, no Node at runtime, the `contracts/` API stays law.

## Decision

1. **Framework:** Svelte 5 + TypeScript, built as a plain static SPA (no SvelteKit, no SSR). The existing hash router (`#/`, `#/p/{slug}`, `#/settings`, `#/achievements`) is kept.
2. **Bundler:** Vite. Output goes to `frontend/dist/`, mounted by FastAPI `StaticFiles` (`html=True`); `/api` routes are unchanged.
3. **Styling/components:** Tailwind CSS v4 with design tokens as CSS variables, plus shadcn-svelte (bits-ui primitives, copied into the repo, so they are plain reviewable source). Dialog/drawer, popover, tooltip, tabs and toast come from it with correct ARIA and focus handling.
4. **Icons:** lucide-svelte (tree-shaken per icon).
5. **Theming:** `prefers-color-scheme` by default, manual light/dark/system toggle persisted in `localStorage`, applied as a `dark` class on `<html>` before first paint (inline script in `index.html`, no flash). All colours are semantic tokens (`--background`, `--card`, `--accent`, ...).
6. **Typed API client:** `app.js` OPERATIONS table becomes `src/lib/api.ts`, with types generated from `contracts/openapi.yaml` (`openapi-typescript`); the generated file is committed and checked for freshness in CI, so the contract stays the single source of truth.

### Docker (single container, no Node at runtime)

```
FROM node:22-slim AS web          # build stage only, discarded
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build                 # -> /web/dist
FROM python:3.12-slim             # unchanged runtime stage
COPY --from=web /web/dist ./frontend/dist
```
The runtime image keeps its read-only root and non-root user; only static files are added. The build needs registry access to Docker Hub and npm from homeos; `package-lock.json` is committed and `npm ci` is mandatory for reproducibility. `backend/main.py` switches its static mount to `frontend/dist` as part of FE-11.

### Migration (incremental, always working)

- Vite is introduced beside the current files; the vanilla `index.html`, `app.js`, `dashboard.js`, `settings.js`, `tasks.js`, `apps.js`, `achievements.js` and `token_widget.js` keep working until each is replaced.
- Order: (a) scaffold + api client + theme + shell, (b) catalogue homepage (FE-11) on `#/`, (c) legacy views mounted unchanged inside the shell via a `LegacyView` wrapper that imports the old module and calls its existing render function into a div, (d) port settings, tasks, achievements, token widget one per task, deleting the old file and its text test when the Svelte replacement and its Vitest test land.
- No view is removed before its replacement passes the same behaviours (HL-03 actions with confirmation, etc.).

### Testing in CI

- **Unit/component:** Vitest + @testing-library/svelte (jsdom) for the store, api client, and components. This replaces the text-based pytest checks as views are ported; the existing `frontend/tests/*.py` stay for legacy files until deleted.
- **Browser:** Playwright (Chromium) smoke against a sim-mode server for the homepage at desktop and phone widths, theme toggle, an action flow; screenshots saved as job artifacts.
- **CI changes** (`.gitlab-ci.yml`, not done here): add a `web` job running `npm ci && npm run check && npm run test && npm run build` in `project-atlas/frontend`; add `playwright install chromium` plus a `e2e` job (allow_failure until stable); keep `pytest` unchanged. The NightShift gate (`nightshift.toml` verify) and its command allowlist must add `npm`/`node` before JS tests count towards the gate; until then JS tests run only in the separate CI jobs above.
- **Runner finding:** the runner is a shell executor with no `image:`, so jobs use whatever is installed on the runner host. Node v22.14.0 / npm 10.9.2 exist on this development machine (`~/.local/bin`); it is **unverified** whether the GitLab runner host (nightshift-vm) has Node, and no CI file or homelab doc (`~/src/homelab/ci/`) provides it. Playwright additionally needs Chromium and system libraries. Operator action needed (see below).

## Consequences

- Positive: accessible, consistent components; small bundles (Svelte compiles away its runtime); contract-typed client; dark mode from tokens; reviewable diffs because component source lives in the repo.
- Negative: a Node toolchain in the dev loop and image build (slower builds, npm supply-chain surface mitigated by lockfile and `npm ci`); CI and gate need Node; the architecture principle "agent-friendly, no build step" is withdrawn.
- FE-07 (UI-specialist CSS brief) is superseded: component visuals now come from shadcn-svelte plus tokens, not an external model's CSS diff. The operator withdraws FE-07 in `tasks.toml`.

## Rejected alternatives

| Option | Why not |
|---|---|
| **React + Vite + shadcn/ui + Tailwind** | Best ecosystem and most model familiarity, and equally capable. Rejected on weight and boilerplate: larger runtime, hook rules and re-render pitfalls for a small single-user app; Svelte's reactive stores map directly onto the existing store/SSE design. A close second: revisit only if a needed library exists solely for React. |
| **Keep vanilla JS + Open Props / hand-built CSS** (no build) | Preserves the tiny toolchain and the current text tests, but accessible drawer, popover, focus trap and keyboard navigation would be hand-written and maintained, and the result is unlikely to reach the target polish. Also what FE-07 tried to outsource. |
| SvelteKit (static adapter) | Adds routing/SSR conventions we do not need; hash router already works. |
