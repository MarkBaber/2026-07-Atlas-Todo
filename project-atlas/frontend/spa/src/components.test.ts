import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/svelte';
import AppCard from './components/AppCard.svelte';
import AppDrawer from './components/AppDrawer.svelte';
import Catalogue from './components/Catalogue.svelte';
import ProjectsSection from './components/ProjectsSection.svelte';
import TokenWidget from './components/TokenWidget.svelte';
import { catalogue } from '$lib/apps.svelte';
import { store } from '$lib/store.svelte';
import { makeApp } from './test-fixtures';

function stubApps(apps: unknown, ok = true) {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(ok ? apps : { title: 'Server Error' }), { status: ok ? 200 : 500 })));
}
beforeEach(() => {
  catalogue.apps = null;
  catalogue.error = null;
  catalogue.loading = true;
  localStorage.clear();
});
afterEach(() => vi.unstubAllGlobals());

describe('AppCard', () => {
  it('shows title, tags, 4 feature chips with +N more, sha, behind and pipeline', () => {
    render(AppCard, { app: makeApp(), checkedAt: Date.now(), onopen: () => {} });
    expect(screen.getByRole('heading', { name: 'Atlas' })).toBeInTheDocument();
    expect(screen.getByText('homelab')).toBeInTheDocument();
    expect(screen.getAllByRole('listitem').filter((li) => ['One', 'Two', 'Three', 'Four'].includes(li.textContent?.trim() ?? ''))).toHaveLength(4);
    expect(screen.queryByText('Five')).toBeNull();
    expect(screen.getByRole('button', { name: /Show 2 more features/ })).toHaveTextContent('+2 more');
    expect(screen.getByTestId('deployed-sha')).toHaveTextContent('abcdef01');
    expect(screen.getByTestId('behind')).toHaveTextContent('2 behind main');
    expect(screen.getByTestId('pipeline-status')).toHaveTextContent('pipeline success');
    expect(screen.getByRole('img', { name: 'Health: up' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open Atlas' })).toHaveAttribute('href', 'https://atlas.lab.example');
    expect(screen.getByRole('link', { name: /Public site/ })).toHaveAttribute('href', 'https://atlas.example.org');
  });
  it('draws the generated fallback when image_url is null, and the image otherwise', () => {
    const { unmount } = render(AppCard, { app: makeApp({ name: 'foundry', title: 'Foundry' }), checkedAt: null, onopen: () => {} });
    expect(screen.getByTestId('hero-fallback')).toHaveTextContent('F');
    unmount();
    render(AppCard, { app: makeApp({ image_url: '/static/img/apps/atlas.svg' }), checkedAt: null, onopen: () => {} });
    expect(document.querySelector('img')).toHaveAttribute('src', '/static/img/apps/atlas.svg');
  });
  it('opens details from the title button', async () => {
    const onopen = vi.fn();
    render(AppCard, { app: makeApp(), checkedAt: null, onopen });
    await fireEvent.click(screen.getByRole('button', { name: 'Open details for Atlas' }));
    expect(onopen).toHaveBeenCalled();
  });
});

describe('AppDrawer', () => {
  it('lists all features and history; promote and rollback follow the HL-03 rules', async () => {
    const onaction = vi.fn();
    const app = makeApp({ main: { sha: 'x', behind: 0, pipeline_id: 1, pipeline_status: 'success' }, deployed: { sha: 'a', previous: null, at: null } });
    render(AppDrawer, { app, open: true, checkedAt: null, onaction });
    const drawer = await screen.findByTestId('app-drawer');
    expect(within(screen.getByTestId('drawer-features')).getAllByRole('listitem')).toHaveLength(6);
    expect(within(screen.getByTestId('drawer-history')).getAllByRole('listitem')).toHaveLength(1);
    expect(drawer.querySelector('[data-action="promote"]')).toBeDisabled();
    expect(drawer.querySelector('[data-action="rollback"]')).toBeDisabled();
    await fireEvent.click(drawer.querySelector('[data-action="backup"]')!);
    expect(onaction).toHaveBeenCalledWith(app, 'backup');
  });
  it('enables promote when behind main with a green pipeline', async () => {
    render(AppDrawer, { app: makeApp(), open: true, checkedAt: null, onaction: () => {} });
    const drawer = await screen.findByTestId('app-drawer');
    expect(drawer.querySelector('[data-action="promote"]')).toBeEnabled();
  });
});

describe('Catalogue', () => {
  it('shows skeletons, then cards; search narrows; clear restores; no-match state', async () => {
    stubApps([makeApp(), makeApp({ name: 'cradle', title: 'CRADLE', tags: ['family'], synopsis: 'newborn tracker', features: [] })]);
    render(Catalogue);
    expect(screen.getByTestId('skeletons')).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByTestId('app-card')).toHaveLength(2));
    await fireEvent.input(screen.getByTestId('search'), { target: { value: 'newborn' } });
    expect(screen.getAllByTestId('app-card')).toHaveLength(1);
    expect(screen.getByTestId('result-count')).toHaveTextContent('1 of 2 apps');
    await fireEvent.input(screen.getByTestId('search'), { target: { value: 'nothing-like-this' } });
    expect(screen.getByTestId('no-matches')).toBeInTheDocument();
    await fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
    expect(screen.getAllByTestId('app-card')).toHaveLength(2);
  });
  it('filters by tag and health and toggles the list view', async () => {
    stubApps([makeApp(), makeApp({ name: 'cradle', title: 'CRADLE', tags: ['family'], health: 'down' })]);
    render(Catalogue);
    await waitFor(() => expect(screen.getAllByTestId('app-card')).toHaveLength(2));
    await fireEvent.click(screen.getByTestId('tag-family'));
    expect(screen.getAllByTestId('app-card')).toHaveLength(1);
    await fireEvent.click(screen.getByTestId('tag-family'));
    await fireEvent.click(screen.getByTestId('health-down'));
    expect(screen.getByTestId('app-card')).toHaveAttribute('data-app', 'cradle');
    await fireEvent.click(screen.getByTestId('view-list'));
    expect(screen.getByTestId('app-card')).toHaveAttribute('data-view', 'list');
  });
  it('shows an error state with retry', async () => {
    stubApps(null, false);
    render(Catalogue);
    expect(await screen.findByTestId('apps-error')).toHaveTextContent('Server Error');
    expect(screen.getByRole('button', { name: /Try again/ })).toBeInTheDocument();
  });
  it('shows the empty state', async () => {
    stubApps([]);
    render(Catalogue);
    expect(await screen.findByTestId('apps-empty')).toHaveTextContent('No apps in the inventory.');
  });
  it('asks for confirmation before promote', async () => {
    const calls: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? 'GET'} ${url}`);
      if (url === '/api/apps') return new Response(JSON.stringify([makeApp()]), { status: 200 });
      return new Response(JSON.stringify({ job_id: 11, status: 'success', log: 'ok' }), { status: 200 });
    }));
    render(Catalogue);
    await fireEvent.click(await screen.findByRole('button', { name: 'Open details for Atlas' }));
    const promote = (await screen.findByTestId('app-drawer')).querySelector('[data-action="promote"]')!;
    await fireEvent.click(promote);
    expect(await screen.findByText('Promote atlas to fedcba98?')).toBeInTheDocument();
    expect(calls.some((c) => c.includes('/actions/promote'))).toBe(false);
    await fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(calls.some((c) => c.includes('/actions/promote'))).toBe(false);
    await fireEvent.click(promote);
    await fireEvent.click(await screen.findByTestId('confirm-action'));
    await waitFor(() => expect(calls).toContain('POST /api/apps/atlas/actions/promote'));
  });
});

describe('ProjectsSection', () => {
  it('renders the empty state', () => {
    store.projects = [];
    render(ProjectsSection);
    expect(screen.getByTestId('project-empty')).toHaveTextContent('No projects yet.');
  });
  it('renders ring, percent and streak', () => {
    store.projects = [{ id: 1, name: 'Home', slug: 'home', status: 'active' }];
    store.tasks = { 1: [{ id: 1, project_id: 1, title: 't', status: 'done', priority: 'low' }, { id: 2, project_id: 1, title: 'u', status: 'todo', priority: 'low' }] };
    store.gamification = { total_xp: 10, level: 1, current_streak: 3, longest_streak: 3 };
    render(ProjectsSection);
    expect(screen.getByTestId('progress-ring')).toHaveAttribute('aria-label', '50 percent complete');
    expect(screen.getByText('Streak: 3 d')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Home' })).toHaveAttribute('href', '#/p/home');
  });
});

describe('TokenWidget', () => {
  it('reflects the block level', () => {
    store.tokens = { window_usage: 1000, budget: 1000, remaining: 0, reset_eta: null };
    const { container } = render(TokenWidget);
    expect(container.querySelector('[data-token-widget]')).toHaveAttribute('data-level', 'block');
    expect(screen.getByRole('button', { name: /Blocked until the window resets/ })).toBeInTheDocument();
  });
});
