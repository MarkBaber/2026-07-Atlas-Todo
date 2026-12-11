import { describe, it, expect, beforeEach, vi } from 'vitest';
import { reduceEvent, store, upsertTask } from './store.svelte';

beforeEach(() => {
  store.tokens = { window_usage: 100, budget: 1000, remaining: 900, reset_eta: null };
  store.runs = {};
  store.tasks = {};
  store.badgeToast = null;
  vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })));
});

describe('SSE reducer', () => {
  it('token_debit updates usage and derives the budget', () => {
    reduceEvent('token_debit', { window_usage: 400, remaining: 600, reset_eta: '2026-12-10T15:00:00Z' });
    expect(store.tokens).toEqual({ window_usage: 400, remaining: 600, budget: 1000, reset_eta: '2026-12-10T15:00:00Z' });
  });
  it('token_window_reset zeroes usage and clears the eta', () => {
    reduceEvent('token_window_reset', { budget: 2000 });
    expect(store.tokens).toEqual({ window_usage: 0, budget: 2000, remaining: 2000, reset_eta: null });
  });
  it('run_status records the run and its questions; run_completed overwrites the status', () => {
    reduceEvent('run_status', { run_id: 4, task_id: 9, status: 'awaiting_input', questions: [{ id: 'q', question: 'Which?' }] });
    expect(store.runs[4]).toMatchObject({ id: 4, task_id: 9, status: 'awaiting_input', questions: [{ id: 'q', question: 'Which?' }] });
    reduceEvent('run_completed', { run_id: 4, task_id: 9, status: 'done' });
    expect(store.runs[4].status).toBe('done');
    expect(store.runs[4].questions).toBeTruthy();
  });
  it('badge_unlocked drives the toast payload', () => {
    reduceEvent('badge_unlocked', { key: 'first_blood' });
    expect(store.badgeToast).toEqual({ key: 'first_blood' });
  });
  it('upsertTask replaces by id or appends', () => {
    upsertTask({ id: 1, project_id: 2, title: 'a', status: 'todo', priority: 'low' });
    upsertTask({ id: 1, project_id: 2, title: 'a', status: 'done', priority: 'low' });
    upsertTask({ id: 2, project_id: 2, title: 'b', status: 'todo', priority: 'low' });
    expect(store.tasks[2].map((t) => t.status)).toEqual(['done', 'todo']);
  });
});
