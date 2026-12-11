// Single store (Svelte 5 runes) ported from the legacy app.js: REST loaders, SSE reducer,
// 10 s polling fallback while the stream is down. Writes come only from API responses and SSE events.
import { api } from './api';
import type { Achievement, ClaudeRun, Gamification, Project, Task, TokenStatus } from './types';

export const SSE_EVENTS = [
  'run_status', 'run_completed', 'token_debit', 'token_window_reset', 'badge_unlocked', 'todo_synced', 'streak_at_risk',
] as const;
export const POLL_MS = 10000;

export interface BadgePayload { key: string; [k: string]: unknown }
type RunRec = Partial<ClaudeRun> & { id: number };

export const store = $state({
  projects: null as Project[] | null,
  tasks: {} as Record<number, Task[]>,
  tokens: null as TokenStatus | null,
  gamification: null as Gamification | null,
  achievements: null as Achievement[] | null,
  badgeToast: null as BadgePayload | null,
  runs: {} as Record<number, RunRec>,
  streakAtRisk: null as unknown,
  lastSync: null as unknown,
  loadError: null as string | null,
});

const warn = (err: unknown) => console.warn('[atlas]', err);

export async function loadProjects(): Promise<Project[]> {
  const projects = await api.listProjects();
  store.projects = projects;
  return projects;
}
export async function loadTasks(projectId: number): Promise<Task[]> {
  const list = await api.listTasks({ project: projectId });
  store.tasks = { ...store.tasks, [projectId]: list };
  return list;
}
export async function loadProjectTasks(): Promise<void> {
  const projects = await loadProjects();
  await Promise.allSettled(projects.map((p) => loadTasks(p.id)));
}
export function upsertTask(task: Task): void {
  const list = store.tasks[task.project_id] ?? [];
  const next = list.some((t) => t.id === task.id) ? list.map((t) => (t.id === task.id ? task : t)) : [...list, task];
  store.tasks = { ...store.tasks, [task.project_id]: next };
}
export async function completeTask(id: number): Promise<Task> {
  const updated = await api.completeTask(id);
  upsertTask(updated);
  void loadGamification().catch(warn);
  return updated;
}
export async function loadRun(runId: number): Promise<ClaudeRun> {
  const run = await api.getClaudeRun(runId);
  store.runs = { ...store.runs, [run.id]: run };
  return run;
}
export async function loadTokens(): Promise<TokenStatus> {
  const tokens = await api.getTokenStatus();
  store.tokens = tokens;
  return tokens;
}
export async function loadGamification(): Promise<Gamification> {
  const g = await api.getGamificationState();
  store.gamification = g;
  return g;
}
export async function loadAchievements(): Promise<Achievement[]> {
  const a = await api.listAchievements();
  store.achievements = a;
  return a;
}

/** Fold one SSE event into the store. Events that lack the full resource refetch it. */
export function reduceEvent(name: string, payload: any): void {
  switch (name) {
    case 'run_status':
    case 'run_completed': {
      const prior = store.runs[payload.run_id] ?? ({} as RunRec);
      const record: RunRec = { ...prior, id: payload.run_id, task_id: payload.task_id, status: payload.status };
      if ('questions' in payload) record.questions = payload.questions;
      store.runs = { ...store.runs, [payload.run_id]: record };
      break;
    }
    case 'token_debit': {
      const prior = store.tokens;
      if (!prior) {
        void loadTokens().catch(warn);
        break;
      }
      store.tokens = {
        ...prior,
        window_usage: payload.window_usage,
        remaining: payload.remaining,
        budget: payload.remaining + payload.window_usage,
        reset_eta: payload.reset_eta,
      };
      break;
    }
    case 'token_window_reset': {
      const prior = store.tokens;
      if (!prior) {
        void loadTokens().catch(warn);
        break;
      }
      store.tokens = { ...prior, window_usage: 0, budget: payload.budget, remaining: payload.budget, reset_eta: null };
      break;
    }
    case 'badge_unlocked':
      store.badgeToast = payload;
      void loadAchievements().catch(warn);
      void loadGamification().catch(warn);
      break;
    case 'todo_synced':
      store.lastSync = payload;
      void loadProjects().catch(warn);
      if (payload.project_id != null) void loadTasks(payload.project_id).catch(warn);
      break;
    case 'streak_at_risk':
      store.streakAtRisk = payload;
      break;
  }
}

/** Refetch every REST resource the store holds (startup, reconnect, polling fallback). */
export async function refreshAll(): Promise<void> {
  const results = await Promise.allSettled([loadProjectTasks(), loadTokens(), loadGamification(), loadAchievements()]);
  for (const r of results) if (r.status === 'rejected') warn(r.reason);
  store.loadError = results[0].status === 'rejected' ? String((results[0] as PromiseRejectedResult).reason?.message ?? 'load failed') : null;
}

/** Subscribe to SSE and fall back to 10 s polling while the stream is down. Returns a disposer. */
export function connectEvents(): () => void {
  let pollTimer: ReturnType<typeof setInterval> | null = null;
  const startPolling = () => {
    if (pollTimer === null) pollTimer = setInterval(() => void refreshAll(), POLL_MS);
  };
  const stopPolling = () => {
    if (pollTimer !== null) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  };
  if (typeof EventSource === 'undefined') {
    startPolling();
    return stopPolling;
  }
  const source = new EventSource('/api/events/stream');
  let errored = false;
  source.onopen = () => {
    stopPolling();
    if (errored) {
      errored = false;
      void refreshAll();
    }
  };
  source.onerror = () => {
    errored = true;
    startPolling();
  };
  for (const name of SSE_EVENTS) {
    source.addEventListener(name, (event) => {
      try {
        reduceEvent(name, JSON.parse((event as MessageEvent).data));
      } catch (err) {
        warn(err);
      }
    });
  }
  return () => {
    stopPolling();
    source.close();
  };
}
