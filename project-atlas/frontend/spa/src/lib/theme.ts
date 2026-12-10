export type Theme = 'light' | 'dark' | 'system';
export const STORAGE_KEY = 'atlas-theme';
const ORDER: Theme[] = ['system', 'light', 'dark'];

export function nextTheme(t: Theme): Theme {
  return ORDER[(ORDER.indexOf(t) + 1) % ORDER.length];
}

export function isDark(t: Theme, prefersDark: boolean): boolean {
  return t === 'dark' || (t === 'system' && prefersDark);
}

export function loadTheme(): Theme {
  const v = localStorage.getItem(STORAGE_KEY);
  return v === 'light' || v === 'dark' ? v : 'system';
}

export function applyTheme(t: Theme): void {
  localStorage.setItem(STORAGE_KEY, t);
  const prefers = window.matchMedia('(prefers-color-scheme: dark)').matches;
  document.documentElement.classList.toggle('dark', isDark(t, prefers));
}
