import type { TokenStatus } from './types';

export const TOKEN_WARN_RATIO = 0.8;
export type TokenLevel = 'ok' | 'warn' | 'block';

export function tokenLevel(t: Pick<TokenStatus, 'window_usage' | 'budget' | 'remaining'>): TokenLevel {
  if (t.remaining <= 0) return 'block';
  if (t.budget > 0 && t.window_usage >= TOKEN_WARN_RATIO * t.budget) return 'warn';
  return 'ok';
}

export const STATE_LABEL: Record<TokenLevel, string> = {
  ok: 'Budget OK',
  warn: 'Budget at 80 % or more',
  block: 'Blocked until the window resets',
};
