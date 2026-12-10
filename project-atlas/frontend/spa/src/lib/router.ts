// Hash router: '#/', '#/p/{slug}', '#/settings', '#/achievements'.
export type Route = { name: 'home' | 'settings' | 'achievements' | 'notfound' } | { name: 'project'; slug: string };

export function parseRoute(hash: string): Route {
  const path = hash.replace(/^#/, '') || '/';
  if (path === '/') return { name: 'home' };
  if (path === '/settings') return { name: 'settings' };
  if (path === '/achievements') return { name: 'achievements' };
  const m = /^\/p\/([^/]+)$/.exec(path);
  if (m) return { name: 'project', slug: decodeURIComponent(m[1]) };
  return { name: 'notfound' };
}
