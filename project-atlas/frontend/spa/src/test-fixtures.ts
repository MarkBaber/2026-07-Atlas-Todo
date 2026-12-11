import type { AppInfo } from '$lib/types';

export function makeApp(over: Partial<AppInfo> = {}): AppInfo {
  return {
    name: 'atlas',
    title: 'Atlas',
    description: 'Front door',
    synopsis: 'Atlas is the homelab front door.',
    features: ['One', 'Two', 'Three', 'Four', 'Five', 'Six'],
    tags: ['homelab', 'dashboard'],
    image_url: null,
    docs_url: null,
    url: 'https://atlas.lab.example',
    public_url: 'https://atlas.example.org',
    health: 'up',
    deployed: { sha: 'abcdef0123456789', previous: '1234567890abcdef', at: '2026-12-01T09:00:00Z' },
    main: { sha: 'fedcba9876543210', behind: 2, pipeline_id: 1, pipeline_status: 'success' },
    history: [{ at: '2026-12-01T09:00:00Z', action: 'deploy', sha: 'abcdef0123456789', result: 'ok' }],
    work: null,
    ...over,
  };
}
