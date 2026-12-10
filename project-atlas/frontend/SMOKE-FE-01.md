# FE-01 manual smoke checklist

`static/js/app.js` is not executed by the project gate (no JS runtime on the allowlist),
so run this by hand in a browser against a running backend before merging.

Start the backend, open the app root in a browser, and open the devtools console and Network tab.

## Boot

- [ ] Page loads with no uncaught exceptions in the console.
- [ ] `document.body.dataset.route` is `dashboard` on `/` (no hash).
- [ ] Network shows `GET /api/projects`, `/api/tokens/status`, `/api/gamification/state`,
      `/api/gamification/achievements` once each on load.
- [ ] Network shows one open `GET /api/events/stream` (EventStream, kept open).
- [ ] `window.Atlas.store.get().projects` is an array after load.

## Router

- [ ] `#/p/some-slug` sets route `project`; `window.Atlas.route()` returns `{name: 'project', slug: 'some-slug'}`.
- [ ] `#/settings` and `#/achievements` set their routes.
- [ ] `#/nope` sets route `notFound`.
- [ ] Changing the hash updates `body[data-route]` without a page reload.

## Store and mutations

- [ ] `window.Atlas.store.commit` and `window.Atlas.store.set` are undefined (store is read-only).
- [ ] Completing a task (`window.Atlas.completeTask(id)`) issues one `POST /api/tasks/{id}/complete`
      and the store task list updates from the response, not before it.
- [ ] Triggering a `todo_synced` event (run a TODO scan) refetches projects and the matching task list.
- [ ] A `token_debit` event updates `store.tokens` and `budget` equals `remaining + window_usage`.

## Realtime fallback

- [ ] Stop the backend while the page is open: the console shows a warning, and `GET /api/projects`
      repeats about every 10 seconds (polling fallback).
- [ ] Restart the backend: the stream reopens, polling stops, and REST resources refetch once.

## Storage and hygiene

- [ ] No `localStorage` or `sessionStorage` entries are created by the app (Application tab is empty).
- [ ] No console errors other than the expected warnings listed above.
