// Apps catalogue state + the GitLab job follow loop (ported from apps.js: 3 s job poll, 30 s refresh).
import { api, describeError } from './api';
import { APPS_REFRESH_MS, JOB_DONE, JOB_POLL_MS, confirmText, type Action } from './apps';
import { toastError, toastSuccess } from './toast.svelte';
import type { AppInfo } from './types';

export const catalogue = $state({
  apps: null as AppInfo[] | null,
  error: null as string | null,
  loading: true,
  checkedAt: null as number | null,
});

export const job = $state({
  open: false,
  title: '',
  status: '',
  log: '',
  webUrl: null as string | null,
  running: false,
});

let jobTimer: ReturnType<typeof setTimeout> | null = null;

export async function loadApps(): Promise<void> {
  try {
    catalogue.apps = await api.listApps();
    catalogue.error = null;
    catalogue.checkedAt = Date.now();
  } catch (e) {
    catalogue.error = describeError(e);
  } finally {
    catalogue.loading = false;
  }
}

/** Refresh every 30 s; returns a disposer. */
export function startAppsRefresh(): () => void {
  void loadApps();
  const t = setInterval(() => void loadApps(), APPS_REFRESH_MS);
  return () => clearInterval(t);
}

function showPanel(title: string): void {
  if (jobTimer) clearTimeout(jobTimer);
  job.open = true;
  job.title = title;
  job.status = 'starting';
  job.log = '';
  job.webUrl = null;
  job.running = true;
}

export function closeJob(): void {
  if (jobTimer) clearTimeout(jobTimer);
  job.open = false;
  job.running = false;
}

/** The caller has already confirmed promote/rollback with a dialog (see confirmText). */
export async function startAction(app: AppInfo, action: Action): Promise<void> {
  showPanel(action + ' ' + app.name);
  try {
    const started = await api.runAppAction(app.name, action);
    void pollJob(app.name, started.job_id, action + ' ' + app.name);
  } catch (e) {
    job.status = 'failed to start: ' + describeError(e);
    job.running = false;
    toastError(`Could not start ${action}`, describeError(e));
  }
}

export async function startNewApp(body: { name: string; title?: string; port?: number; brief?: string }): Promise<boolean> {
  showPanel('new app ' + body.name);
  try {
    const started = await api.createApp(body);
    void pollJob(null, started.job_id, 'new app ' + body.name);
    return true;
  } catch (e) {
    job.status = 'failed to start: ' + describeError(e);
    job.running = false;
    toastError('Could not create app', describeError(e));
    return false;
  }
}

/** name === null polls the homelab project's job (the hl:new-app run). */
export async function pollJob(name: string | null, jobId: number, label = ''): Promise<void> {
  let done = false;
  try {
    const j = await api.getAppJob(name, jobId);
    job.status = j.status;
    job.log = j.log || '';
    if (j.web_url) job.webUrl = j.web_url;
    done = JOB_DONE.includes(j.status);
  } catch (e) {
    job.status = 'poll error: ' + describeError(e);
  }
  if (done) {
    job.running = false;
    void loadApps();
    (job.status === 'success' ? toastSuccess : toastError)(`${label || 'Job'}: ${job.status}`);
  } else {
    jobTimer = setTimeout(() => void pollJob(name, jobId, label), JOB_POLL_MS);
  }
}

export { confirmText };
