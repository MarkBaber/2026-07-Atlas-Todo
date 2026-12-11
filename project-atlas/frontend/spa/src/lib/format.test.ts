import { describe, it, expect } from 'vitest';
import { ago, compact, formatCountdown, short } from './format';
import { tokenLevel } from './token';
import { progressFor } from './progress';

describe('format', () => {
  const now = Date.parse('2026-12-10T12:00:00Z');
  it('shortens shas', () => {
    expect(short('0123456789abcdef')).toBe('01234567');
    expect(short(null)).toBe('none');
  });
  it('ago thresholds match the legacy page', () => {
    expect(ago(null, now)).toBe('unknown time');
    expect(ago('2026-12-10T11:59:00Z', now)).toBe('just now');
    expect(ago('2026-12-10T11:30:00Z', now)).toBe('30 min ago');
    expect(ago('2026-12-10T06:00:00Z', now)).toBe('6 h ago');
    expect(ago('2026-12-05T12:00:00Z', now)).toBe('5 d ago');
  });
  it('formats countdowns', () => {
    expect(formatCountdown('2026-12-10T14:05:00Z', now)).toBe('2h 05m');
    expect(formatCountdown('2026-12-10T12:04:09Z', now)).toBe('4m 09s');
    expect(formatCountdown(null, now)).toBe('');
    expect(formatCountdown('2026-12-10T11:00:00Z', now)).toBe('0m 00s');
  });
  it('compacts numbers', () => {
    expect(compact(950)).toBe('950');
    expect(compact(1_000_000)).toBe('1M');
    expect(compact(12_500)).toBe('13k');
  });
});

describe('token level', () => {
  it('ok / warn at 80 % / block at none left', () => {
    expect(tokenLevel({ window_usage: 10, budget: 100, remaining: 90 })).toBe('ok');
    expect(tokenLevel({ window_usage: 80, budget: 100, remaining: 20 })).toBe('warn');
    expect(tokenLevel({ window_usage: 100, budget: 100, remaining: 0 })).toBe('block');
  });
});

describe('progressFor (backend/core/progress.py rule)', () => {
  it('override wins; archived tasks are not counted; null while loading', () => {
    expect(progressFor({ progress_override: 40 }, undefined)).toBe(40);
    expect(progressFor({}, undefined)).toBeNull();
    expect(progressFor({}, [])).toBe(0);
    expect(progressFor({}, [{ status: 'done' }, { status: 'todo' }, { status: 'archived' }])).toBe(50);
    expect(progressFor({}, [{ status: 'done' }, { status: 'todo' }, { status: 'todo' }])).toBe(33.33);
  });
});
