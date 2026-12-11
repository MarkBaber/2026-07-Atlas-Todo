import { describe, it, expect, vi, afterEach } from 'vitest';
import { ApiError, api, describeError } from './api';

afterEach(() => vi.unstubAllGlobals());

function stubFetch(status: number, body: unknown) {
  const fn = vi.fn(async (..._a: unknown[]) => new Response(JSON.stringify(body), { status }));
  vi.stubGlobal('fetch', fn);
  return fn;
}

describe('api client', () => {
  it('substitutes path params and sends JSON bodies', async () => {
    const fn = stubFetch(202, { run_id: 7 });
    await api.createClaudeRun({ task_id: 3, mode: 'plan' });
    expect(fn).toHaveBeenCalledWith('/api/claude/runs', expect.objectContaining({ method: 'POST', body: '{"task_id":3,"mode":"plan"}' }));
    stubFetch(200, {});
    const g = vi.fn(async (..._a: unknown[]) => new Response('{}', { status: 200 }));
    vi.stubGlobal('fetch', g);
    await api.runAppAction('my app', 'promote');
    expect(g.mock.calls[0][0]).toBe('/api/apps/my%20app/actions/promote');
  });
  it('throws ApiError carrying the problem body', async () => {
    stubFetch(429, { title: 'Too Many Requests', reset_eta: '2026-12-10T15:00:00Z' });
    await expect(api.getTokenStatus()).rejects.toMatchObject({ status: 429, message: 'Too Many Requests' });
  });
  it('polls new-app jobs on the homelab path', async () => {
    const fn = stubFetch(200, { status: 'running' });
    await api.getAppJob(null, 5);
    expect(fn.mock.calls[0][0]).toBe('/api/apps/new/jobs/5');
  });
});

describe('describeError (tasks.js parity)', () => {
  it('429 mentions reset_eta', () => {
    expect(describeError(new ApiError(429, { reset_eta: '2026-12-10T15:00:00Z' }))).toBe('Token budget exhausted; resets at 2026-12-10T15:00:00Z.');
    expect(describeError(new ApiError(429, {}))).toBe('Token budget exhausted.');
  });
  it('409 explains the queue', () => {
    expect(describeError(new ApiError(409, {}))).toContain('Run queue is full');
  });
  it('joins title and detail, falls back to the message', () => {
    expect(describeError(new ApiError(404, { title: 'Not Found', detail: 'Run 1 not found.' }))).toBe('Not Found - Run 1 not found.');
    expect(describeError(new Error('boom'))).toBe('boom');
  });
});
