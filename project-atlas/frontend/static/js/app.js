// App bootstrap: contract-typed API client, single store, hash router, SSE subscriber.
// Contracts are law: contracts/openapi.yaml (REST) and contracts/sse-events.md (SSE).
// Store writes come only from API responses and SSE events. No UI polish here.
'use strict';

const API_BASE = '';
const POLL_MS = 10000;

/**
 * @typedef {Object} Project
 * @property {number} id
 * @property {string} name
 * @property {string} slug
 * @property {'active'|'paused'|'done'} status
 */

/**
 * @typedef {Object} Task
 * @property {number} id
 * @property {number} project_id
 * @property {string} title
 * @property {'todo'|'doing'|'done'|'archived'} status
 * @property {'low'|'med'|'high'} priority
 */

/**
 * @typedef {Object} TokenStatus
 * @property {number} window_usage
 * @property {number} budget
 * @property {number} remaining
 * @property {string|null} reset_eta
 * @property {number} burn_rate
 */

/**
 * @typedef {Object} GamificationState
 * @property {number} total_xp
 * @property {number} level
 * @property {number} current_streak
 * @property {number} longest_streak
 * @property {string|null} [last_active_date]
 */

/**
 * @typedef {Object} Achievement
 * @property {number} id
 * @property {string} key
 * @property {string} unlocked_at
 * @property {number} event_id
 */

/**
 * @typedef {Object} ClaudeRun
 * @property {number} id
 * @property {number} task_id
 * @property {'queued'|'running'|'awaiting_input'|'done'|'failed'} status
 * @property {object|null} [prompt_context]
 * @property {object|null} [result]
 * @property {string|null} [error]
 */

/** Every operation in contracts/openapi.yaml: operationId -> [method, path]. */
const OPERATIONS = Object.freeze({
  listProjects: ['GET', '/api/projects'],
  createProject: ['POST', '/api/projects'],
  getProject: ['GET', '/api/projects/{id}'],
  updateProject: ['PATCH', '/api/projects/{id}'],
  deleteProject: ['DELETE', '/api/projects/{id}'],
  listTasks: ['GET', '/api/tasks'],
  createTask: ['POST', '/api/tasks'],
  updateTask: ['PATCH', '/api/tasks/{id}'],
  completeTask: ['POST', '/api/tasks/{id}/complete'],
  search: ['GET', '/api/search'],
  listApps: ['GET', '/api/apps'],
  createApp: ['POST', '/api/apps/new'],
  getNewAppJob: ['GET', '/api/apps/new/jobs/{job_id}'],
  runAppAction: ['POST', '/api/apps/{name}/actions/{action}'],
  getAppJob: ['GET', '/api/apps/{name}/jobs/{job_id}'],
  listTags: ['GET', '/api/tags'],
  createTag: ['POST', '/api/tags'],
  deleteTag: ['DELETE', '/api/tags/{id}'],
  mergeTag: ['POST', '/api/tags/{id}/merge'],
  scanTodo: ['POST', '/api/todo/scan'],
  listTodoConflicts: ['GET', '/api/todo/conflicts'],
  resolveTodoConflict: ['POST', '/api/todo/conflicts/{id}/resolve'],
  createClaudeRun: ['POST', '/api/claude/runs'],
  getClaudeRun: ['GET', '/api/claude/runs/{id}'],
  answerClaudeRun: ['POST', '/api/claude/runs/{id}/input'],
  cancelClaudeRun: ['POST', '/api/claude/runs/{id}/cancel'],
  listClaudeSuggestions: ['GET', '/api/claude/suggestions'],
  getTokenStatus: ['GET', '/api/tokens/status'],
  listTokenLedger: ['GET', '/api/tokens/ledger'],
  createTokenCorrection: ['POST', '/api/tokens/ledger/correction'],
  getPrefs: ['GET', '/api/prefs'],
  updatePrefs: ['PATCH', '/api/prefs'],
  getGamificationState: ['GET', '/api/gamification/state'],
  listAchievements: ['GET', '/api/gamification/achievements'],
  streamEvents: ['GET', '/api/events/stream'],
});

/** SSE event names from contracts/sse-events.md. */
const SSE_EVENTS = Object.freeze([
  'run_status',
  'run_completed',
  'token_debit',
  'token_window_reset',
  'badge_unlocked',
  'todo_synced',
  'streak_at_risk',
]);

/** Problem+json error from the API (RFC 7807). */
class ApiError extends Error {
  /**
   * @param {number} status HTTP status code
   * @param {unknown} problem parsed problem+json body, or null
   */
  constructor(status, problem) {
    const title =
      problem && typeof problem === 'object' && 'title' in problem
        ? String(problem.title)
        : `HTTP ${status}`;
    super(title);
    this.name = 'ApiError';
    this.status = status;
    this.problem = problem;
  }
}

/**
 * Single fetch call site: maps an operationId to its contract method and path.
 * @param {string} op operationId from contracts/openapi.yaml
 * @param {{params?: Object<string, string|number>, query?: Object<string, unknown>, body?: unknown}} [opts]
 * @returns {Promise<any>}
 */
async function call(op, opts = {}) {
  const entry = OPERATIONS[op];
  if (!entry) throw new Error(`unknown operation: ${op}`);
  const [method, template] = entry;
  const params = opts.params || {};
  let path = template.replace(/\{(\w+)\}/g, (_, key) => encodeURIComponent(String(params[key])));
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(opts.query || {})) {
    if (value !== undefined && value !== null) qs.set(key, String(value));
  }
  const suffix = qs.toString();
  if (suffix) path += `?${suffix}`;
  const init = { method, headers: { Accept: 'application/json' } };
  if (opts.body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(opts.body);
  }
  const res = await fetch(API_BASE + path, init);
  if (res.status === 204) return undefined;
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

/** Typed wrappers for the operations the store uses. */
const api = {
  /** @returns {Promise<Project[]>} */
  listProjects: () => call('listProjects'),
  /** @param {{project?: number}} query @returns {Promise<Task[]>} */
  listTasks: (query) => call('listTasks', { query }),
  /** @param {number} id @returns {Promise<Task>} */
  completeTask: (id) => call('completeTask', { params: { id } }),
  /** @returns {Promise<TokenStatus>} */
  getTokenStatus: () => call('getTokenStatus'),
  /** @returns {Promise<GamificationState>} */
  getGamificationState: () => call('getGamificationState'),
  /** @returns {Promise<Achievement[]>} */
  listAchievements: () => call('listAchievements'),
  /** @param {{task_id: number, mode: 'plan'|'execute'}} body @returns {Promise<{run_id: number}>} */
  createClaudeRun: (body) => call('createClaudeRun', { body }),
  /** @param {number} id @param {string} answer @returns {Promise<ClaudeRun>} */
  answerClaudeRun: (id, answer) => call('answerClaudeRun', { params: { id }, body: { answer } }),
  /** @param {number} id @returns {Promise<ClaudeRun>} */
  cancelClaudeRun: (id) => call('cancelClaudeRun', { params: { id } }),
  /** @param {number} id @returns {Promise<ClaudeRun>} */
  getClaudeRun: (id) => call('getClaudeRun', { params: { id } }),
  /** @returns {Promise<object>} prefs (contracts/schemas/prefs.json) */
  getPrefs: () => call('getPrefs'),
  /** @param {object} body contracts/schemas/prefs_update.json @returns {Promise<object>} */
  updatePrefs: (body) => call('updatePrefs', { body }),
  /** @param {{delta: number, reason: string}} body @returns {Promise<object>} the appended ledger row */
  createTokenCorrection: (body) => call('createTokenCorrection', { body }),
};

/** @param {unknown} err */
function warn(err) {
  console.warn('[atlas]', err);
}

/**
 * Minimal observable store. Only the mutation section below may call commit.
 * @param {Object<string, any>} initial
 */
function createStore(initial) {
  let state = initial;
  const listeners = new Set();
  return {
    get() {
      return state;
    },
    subscribe(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
    commit(patch) {
      state = { ...state, ...patch };
      for (const fn of listeners) fn(state);
    },
  };
}

const store = createStore({
  projects: null, // Project[] once loaded
  tasks: {}, // project id -> Task[]
  tokens: null, // TokenStatus once loaded
  gamification: null, // GamificationState once loaded
  achievements: null, // Achievement[] once loaded
  badgeToast: null, // last badge_unlocked payload (drives the toast)
  runs: {},// run id -> run record (from SSE and GET /api/claude/runs/{id})
  streakAtRisk: null, // last streak_at_risk payload
  lastSync: null, // last todo_synced payload
});

// MUTATIONS START
// Every store write below comes from an API response or an SSE event. Nothing else commits.

/** @returns {Promise<Project[]>} */
async function loadProjects() {
  const projects = await api.listProjects();
  store.commit({ projects });
  return projects;
}

/** @param {number} projectId @returns {Promise<Task[]>} */
async function loadTasks(projectId) {
  const list = await api.listTasks({ project: projectId });
  store.commit({ tasks: { ...store.get().tasks, [projectId]: list } });
  return list;
}

/** Projects, then each project's tasks (the dashboard derives progress from them). */
async function loadProjectTasks() {
  const projects = await loadProjects();
  await Promise.allSettled(projects.map((p) => loadTasks(p.id)));
}

/** @param {Task} task */
function upsertTask(task) {
  const current = store.get().tasks;
  const list = current[task.project_id] || [];
  const next = list.some((t) => t.id === task.id)
    ? list.map((t) => (t.id === task.id ? task : t))
    : [...list, task];
  store.commit({ tasks: { ...current, [task.project_id]: next } });
}

/** @param {number} id @returns {Promise<Task>} */
async function completeTask(id) {
  const updated = await api.completeTask(id);
  upsertTask(updated);
  return updated;
}

/** @param {number} runId @returns {Promise<ClaudeRun>} */
async function loadRun(runId) {
  const run = await api.getClaudeRun(runId);
  store.commit({ runs: { ...store.get().runs, [run.id]: run } });
  return run;
}

/** @returns {Promise<TokenStatus>} */
async function loadTokens() {
  const tokens = await api.getTokenStatus();
  store.commit({ tokens });
  return tokens;
}

/** @returns {Promise<GamificationState>} */
async function loadGamification() {
  const gamification = await api.getGamificationState();
  store.commit({ gamification });
  return gamification;
}

/** @returns {Promise<Achievement[]>} */
async function loadAchievements() {
  const achievements = await api.listAchievements();
  store.commit({ achievements });
  return achievements;
}

/**
 * Fold one SSE event into the store. Events that lack the full resource refetch it.
 * @param {string} name one of SSE_EVENTS
 * @param {any} payload parsed `data:` JSON
 */
function reduceEvent(name, payload) {
  switch (name) {
    case 'run_status':
    case 'run_completed': {
      const runs = store.get().runs;
      const prior = runs[payload.run_id] || {};
      const record = { ...prior, id: payload.run_id, task_id: payload.task_id, status: payload.status };
      if ('questions' in payload) record.questions = payload.questions;
      if ('error_category' in payload) record.error_category = payload.error_category;
      if ('mode' in payload) record.mode = payload.mode;
      store.commit({ runs: { ...runs, [payload.run_id]: record } });
      break;
    }
    case 'token_debit': {
      const prior = store.get().tokens;
      if (!prior) {
        void loadTokens().catch(warn);
        break;
      }
      store.commit({
        tokens: {
          ...prior,
          window_usage: payload.window_usage,
          remaining: payload.remaining,
          budget: payload.remaining + payload.window_usage,
          reset_eta: payload.reset_eta,
        },
      });
      break;
    }
    case 'token_window_reset': {
      const prior = store.get().tokens;
      if (!prior) {
        void loadTokens().catch(warn);
        break;
      }
      store.commit({
        tokens: {
          ...prior,
          window_usage: 0,
          budget: payload.budget,
          remaining: payload.budget,
          reset_eta: null,
        },
      });
      break;
    }
    case 'badge_unlocked':
      store.commit({ badgeToast: payload });
      void loadAchievements().catch(warn);
      void loadGamification().catch(warn);
      break;
    case 'todo_synced':
      store.commit({ lastSync: payload });
      void loadProjects().catch(warn);
      if (payload.project_id != null) void loadTasks(payload.project_id).catch(warn);
      break;
    case 'streak_at_risk':
      store.commit({ streakAtRisk: payload });
      break;
    default:
      break;
  }
}

// MUTATIONS END

/** Refetch every REST resource the store holds (startup, reconnect, polling fallback). */
async function refreshAll() {
  const results = await Promise.allSettled([
    loadProjectTasks(),
    loadTokens(),
    loadGamification(),
    loadAchievements(),
  ]);
  for (const result of results) {
    if (result.status === 'rejected') warn(result.reason);
  }
}

// ROUTER START
// Hash routes from docs/architecture.md section 8. Route state lives here, not in the store.

/**
 * @param {string} hash location.hash value
 * @returns {{name: 'dashboard'} | {name: 'project', slug: string} | {name: 'settings'} | {name: 'achievements'} | {name: 'notFound'}}
 */
function parseRoute(hash) {
  const path = hash.startsWith('#') ? hash.slice(1) : hash;
  if (path === '' || path === '/') return { name: 'dashboard' };
  if (path.startsWith('/p/')) {
    try {
      const slug = decodeURIComponent(path.slice(3));
      if (slug) return { name: 'project', slug };
    } catch (err) {
      warn(err);
    }
    return { name: 'notFound' };
  }
  if (path === '/settings') return { name: 'settings' };
  if (path === '/achievements') return { name: 'achievements' };
  return { name: 'notFound' };
}

let currentRoute = parseRoute(location.hash);

/** Re-render the shell. Views subscribe to the store themselves in later tasks. */
function render() {
  document.body.dataset.route = currentRoute.name;
}

window.addEventListener('hashchange', () => {
  currentRoute = parseRoute(location.hash);
  render();
});

// ROUTER END

/** Subscribe to SSE and fall back to 10 s polling while the stream is down. */
function connectEvents() {
  let pollTimer = null;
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
    return null;
  }
  const source = new EventSource(API_BASE + '/api/events/stream');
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
      let payload;
      try {
        payload = JSON.parse(event.data);
      } catch (err) {
        warn(err);
        return;
      }
      reduceEvent(name, payload);
    });
  }
  return source;
}

/** Boot: render the route, load REST state, then open the event stream. */
function start() {
  render();
  void refreshAll();
  connectEvents();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', start);
} else {
  start();
}

// Read-only handle for views and the browser console; no commit, no event injection.
window.Atlas = Object.freeze({
  api,
  ApiError,
  store: Object.freeze({ get: store.get, subscribe: store.subscribe }),
  route: () => currentRoute,
  refreshAll,
  completeTask,
  loadRun,
});
