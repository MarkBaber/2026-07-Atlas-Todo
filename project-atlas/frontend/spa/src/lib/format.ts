/** Deployed/main sha shown as 8 chars, 'none' when absent (apps.js short). */
export function short(sha: string | null | undefined): string {
  return sha ? String(sha).slice(0, 8) : 'none';
}

/** Relative time, thresholds ported from apps.js ago(). */
export function ago(iso: string | null | undefined, now: number = Date.now()): string {
  if (!iso) return 'unknown time';
  const secs = Math.max(0, (now - new Date(iso).getTime()) / 1000);
  if (Number.isNaN(secs)) return String(iso);
  if (secs < 90) return 'just now';
  if (secs < 5400) return Math.round(secs / 60) + ' min ago';
  if (secs < 129600) return Math.round(secs / 3600) + ' h ago';
  return Math.round(secs / 86400) + ' d ago';
}

/** Countdown "2h 05m" / "4m 09s" (token_widget.js formatCountdown). */
export function formatCountdown(resetEta: string | null | undefined, nowMs: number): string {
  if (!resetEta) return '';
  const target = Date.parse(resetEta);
  if (Number.isNaN(target)) return '';
  const total = Math.max(0, Math.ceil((target - nowMs) / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  return h > 0 ? `${h}h ${pad(m)}m` : `${m}m ${pad(s)}s`;
}

/** 1.2k / 3.4M style for tight spaces. */
export function compact(n: number): string {
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(n >= 10_000_000 ? 0 : 1).replace(/\.0$/, '') + 'M';
  if (n >= 1000) return (n / 1000).toFixed(n >= 10_000 ? 0 : 1).replace(/\.0$/, '') + 'k';
  return String(n);
}
