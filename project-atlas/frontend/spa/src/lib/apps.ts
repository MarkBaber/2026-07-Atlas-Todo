import type { AppInfo, Health } from './types';
import { short } from './format';

export const APPS_REFRESH_MS = 30000;
export const JOB_POLL_MS = 3000;
export const JOB_DONE = ['success', 'failed', 'canceled', 'skipped'];
export type Action = 'promote' | 'rollback' | 'backup' | 'logs';
export const ACTIONS: Action[] = ['promote', 'rollback', 'backup', 'logs'];

/** Promote only when behind > 0 and pipeline succeeded (HL-03). */
export function actionState(app: AppInfo): Record<Action, boolean> {
  const main = app.main || ({} as AppInfo['main']);
  const dep = app.deployed || ({} as AppInfo['deployed']);
  return {
    promote: (main.behind || 0) > 0 && main.pipeline_status === 'success',
    rollback: !!dep.previous,
    backup: true,
    logs: true,
  };
}

export function confirmText(app: AppInfo, action: Action): string {
  if (action === 'promote') return 'Promote ' + app.name + ' to ' + short((app.main || {}).sha) + '?';
  return 'Roll back ' + app.name + ' to ' + short((app.deployed || {}).previous) + '?';
}

export function healthOf(app: AppInfo): Health {
  return (['up', 'error', 'down'] as const).includes(app.health) ? app.health : 'down';
}

/** Stable 32-bit hash (FNV-1a) of the app name. */
export function hashName(name: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < name.length; i++) {
    h ^= name.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h >>> 0;
}

/** Deterministic fallback hero: gradient hashed from the name plus its initial (FE-10, app_catalog.toml). */
export function fallbackArt(name: string): { background: string; initial: string } {
  const h = hashName(name);
  const hue1 = h % 360;
  const hue2 = (hue1 + 40 + ((h >>> 9) % 70)) % 360;
  const angle = 120 + ((h >>> 17) % 60);
  return {
    background: `linear-gradient(${angle}deg, oklch(0.62 0.17 ${hue1}), oklch(0.5 0.19 ${hue2}))`,
    initial: (name.trim()[0] || '?').toUpperCase(),
  };
}

/** image_url is a path under /static/img/apps/ (or already absolute). */
export function imageSrc(url: string | null | undefined): string | null {
  if (!url) return null;
  return /^(https?:)?\/\//.test(url) || url.startsWith('/') ? url : '/static/img/apps/' + url;
}

export type SortKey = 'name' | 'health' | 'behind' | 'deployed';
export type HealthFilter = 'all' | Health;
export interface Filters { query: string; tags: string[]; health: HealthFilter; sort: SortKey }

export function allTags(apps: AppInfo[]): string[] {
  return [...new Set(apps.flatMap((a) => a.tags ?? []))].sort();
}

export function matches(app: AppInfo, f: Filters): boolean {
  if (f.health !== 'all' && healthOf(app) !== f.health) return false;
  if (f.tags.length && !f.tags.every((t) => (app.tags ?? []).includes(t))) return false;
  const q = f.query.trim().toLowerCase();
  if (!q) return true;
  const hay = [app.name, app.title, app.synopsis, app.description, ...(app.tags ?? []), ...(app.features ?? [])]
    .filter(Boolean)
    .join(' ')
    .toLowerCase();
  return q.split(/\s+/).every((w) => hay.includes(w));
}

const HEALTH_RANK: Record<Health, number> = { error: 0, down: 1, up: 2 };

export function filterSort(apps: AppInfo[], f: Filters): AppInfo[] {
  const out = apps.filter((a) => matches(a, f));
  const label = (a: AppInfo) => (a.title || a.name).toLowerCase();
  const cmp: Record<SortKey, (a: AppInfo, b: AppInfo) => number> = {
    name: (a, b) => label(a).localeCompare(label(b)),
    health: (a, b) => HEALTH_RANK[healthOf(a)] - HEALTH_RANK[healthOf(b)],
    behind: (a, b) => (b.main?.behind ?? -1) - (a.main?.behind ?? -1),
    deployed: (a, b) => Date.parse(b.deployed?.at ?? '') - Date.parse(a.deployed?.at ?? '') || 0,
  };
  return out.sort((a, b) => cmp[f.sort](a, b) || label(a).localeCompare(label(b)));
}

export function pipelineTone(status: string | null | undefined): 'ok' | 'bad' | 'run' | 'none' {
  if (!status) return 'none';
  if (status === 'success') return 'ok';
  if (status === 'failed' || status === 'canceled') return 'bad';
  return 'run';
}
