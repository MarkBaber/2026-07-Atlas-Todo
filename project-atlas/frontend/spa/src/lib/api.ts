// Typed API client: the legacy app.js OPERATIONS table (ADR-003 item 6), one fetch call site.
import type { paths } from './api-types';
import type { AppInfo, Achievement, ClaudeRun, Gamification, JobView, Prefs, Project, Task, TokenStatus } from './types';

export type { paths };

/** Problem+json error from the API (RFC 7807). */
export class ApiError extends Error {
  constructor(public status: number, public problem: unknown) {
    super(
      problem && typeof problem === 'object' && 'title' in problem ? String((problem as { title: unknown }).title) : `HTTP ${status}`,
    );
    this.name = 'ApiError';
  }
}

/** Every operation in contracts/openapi.yaml: operationId -> [method, path]. */
export const OPERATIONS = {
  listProjects: ['GET', '/api/projects'],
  listTasks: ['GET', '/api/tasks'],
  completeTask: ['POST', '/api/tasks/{id}/complete'],
  listApps: ['GET', '/api/apps'],
  createApp: ['POST', '/api/apps/new'],
  getNewAppJob: ['GET', '/api/apps/new/jobs/{job_id}'],
  runAppAction: ['POST', '/api/apps/{name}/actions/{action}'],
  getAppJob: ['GET', '/api/apps/{name}/jobs/{job_id}'],
  createClaudeRun: ['POST', '/api/claude/runs'],
  getClaudeRun: ['GET', '/api/claude/runs/{id}'],
  answerClaudeRun: ['POST', '/api/claude/runs/{id}/input'],
  cancelClaudeRun: ['POST', '/api/claude/runs/{id}/cancel'],
  getTokenStatus: ['GET', '/api/tokens/status'],
  createTokenCorrection: ['POST', '/api/tokens/ledger/correction'],
  getPrefs: ['GET', '/api/prefs'],
  updatePrefs: ['PATCH', '/api/prefs'],
  getGamificationState: ['GET', '/api/gamification/state'],
  listAchievements: ['GET', '/api/gamification/achievements'],
} as const;
export type Operation = keyof typeof OPERATIONS;

interface CallOpts {
  params?: Record<string, string | number>;
  query?: Record<string, unknown>;
  body?: unknown;
}

export async function call<T = unknown>(op: Operation, opts: CallOpts = {}): Promise<T> {
  const [method, template] = OPERATIONS[op];
  const params = opts.params ?? {};
  let path: string = template.replace(/\{(\w+)\}/g, (_, key: string) => encodeURIComponent(String(params[key])));
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(opts.query ?? {})) if (v !== undefined && v !== null) qs.set(k, String(v));
  if (qs.toString()) path += `?${qs}`;
  const headers: Record<string, string> = { Accept: 'application/json' };
  const init: RequestInit = { method, headers };
  if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(opts.body);
  }
  const res = await fetch(path, init);
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

export const api = {
  listProjects: () => call<Project[]>('listProjects'),
  listTasks: (query: { project?: number }) => call<Task[]>('listTasks', { query }),
  completeTask: (id: number) => call<Task>('completeTask', { params: { id } }),
  listApps: () => call<AppInfo[]>('listApps'),
  createApp: (body: { name: string; title?: string; port?: number; brief?: string }) => call<{ job_id: number }>('createApp', { body }),
  runAppAction: (name: string, action: string) => call<{ job_id: number }>('runAppAction', { params: { name, action } }),
  getAppJob: (name: string | null, jobId: number) =>
    name === null ? call<JobView>('getNewAppJob', { params: { job_id: jobId } }) : call<JobView>('getAppJob', { params: { name, job_id: jobId } }),
  getTokenStatus: () => call<TokenStatus>('getTokenStatus'),
  getGamificationState: () => call<Gamification>('getGamificationState'),
  listAchievements: () => call<Achievement[]>('listAchievements'),
  createClaudeRun: (body: { task_id: number; mode: 'plan' | 'execute' }) => call<{ run_id: number }>('createClaudeRun', { body }),
  getClaudeRun: (id: number) => call<ClaudeRun>('getClaudeRun', { params: { id } }),
  answerClaudeRun: (id: number, answer: string) => call<ClaudeRun>('answerClaudeRun', { params: { id }, body: { answer } }),
  cancelClaudeRun: (id: number) => call<ClaudeRun>('cancelClaudeRun', { params: { id } }),
  getPrefs: () => call<Prefs & { id?: number }>('getPrefs'),
  updatePrefs: (body: Prefs) => call<Prefs>('updatePrefs', { body }),
  createTokenCorrection: (body: { delta: number; reason: string }) => call<{ id: number }>('createTokenCorrection', { body }),
};

/** Human text for an error (ported from tasks.js / settings.js describeError). */
export function describeError(err: unknown): string {
  const e = err as { status?: number; problem?: unknown; message?: string } | null;
  const status = e?.status;
  const problem = e?.problem as Record<string, unknown> | null | undefined;
  if (status === 429) {
    const eta = problem && (problem.reset_eta as string | undefined);
    return 'Token budget exhausted' + (eta ? '; resets at ' + eta : '') + '.';
  }
  if (status === 409) return 'Run queue is full or the run cannot accept this action (409). Try again shortly.';
  if (problem && typeof problem === 'object') {
    const parts = [problem.title, problem.detail].filter(Boolean).map(String);
    if (Array.isArray(problem.errors)) {
      for (const x of problem.errors as Record<string, unknown>[]) {
        parts.push(typeof x === 'string' ? x : [x.field ?? x.loc, x.message ?? x.msg].filter(Boolean).join(': '));
      }
    }
    if (parts.length) return parts.join(' - ');
  }
  return e?.message || 'Request failed';
}
