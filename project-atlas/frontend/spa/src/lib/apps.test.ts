import { describe, it, expect } from 'vitest';
import { actionState, allTags, confirmText, fallbackArt, filterSort, imageSrc, type Filters } from './apps';
import { makeApp } from '../test-fixtures';

const f = (o: Partial<Filters> = {}): Filters => ({ query: '', tags: [], health: 'all', sort: 'name', ...o });

describe('actionState (HL-03)', () => {
  it('enables promote only when behind > 0 and the pipeline succeeded', () => {
    expect(actionState(makeApp()).promote).toBe(true);
    expect(actionState(makeApp({ main: { sha: 'x', behind: 0, pipeline_id: 1, pipeline_status: 'success' } })).promote).toBe(false);
    expect(actionState(makeApp({ main: { sha: 'x', behind: 3, pipeline_id: 1, pipeline_status: 'failed' } })).promote).toBe(false);
    expect(actionState(makeApp({ main: { sha: 'x', behind: null, pipeline_id: null, pipeline_status: null } })).promote).toBe(false);
  });
  it('enables rollback only with a previous deploy; backup and logs always', () => {
    const a = makeApp({ deployed: { sha: 'a', previous: null, at: null } });
    expect(actionState(a)).toEqual({ promote: true, rollback: false, backup: true, logs: true });
  });
  it('builds the legacy confirmation text', () => {
    expect(confirmText(makeApp(), 'promote')).toBe('Promote atlas to fedcba98?');
    expect(confirmText(makeApp(), 'rollback')).toBe('Roll back atlas to 12345678?');
  });
});

describe('fallback art', () => {
  it('is deterministic per name, differs between names and carries the initial', () => {
    expect(fallbackArt('foundry')).toEqual(fallbackArt('foundry'));
    expect(fallbackArt('foundry').background).not.toBe(fallbackArt('cradle').background);
    expect(fallbackArt('foundry').initial).toBe('F');
  });
  it('resolves image paths', () => {
    expect(imageSrc(null)).toBeNull();
    expect(imageSrc('/static/img/apps/a.svg')).toBe('/static/img/apps/a.svg');
    expect(imageSrc('a.svg')).toBe('/static/img/apps/a.svg');
  });
});

describe('filter and sort', () => {
  const apps = [
    makeApp({ name: 'b', title: 'Bravo', health: 'down', tags: ['x'], main: { sha: null, behind: 5, pipeline_id: null, pipeline_status: null } }),
    makeApp({ name: 'a', title: 'Alpha', health: 'up', tags: ['x', 'y'] }),
    makeApp({ name: 'c', title: 'Charlie', health: 'error', tags: [], synopsis: 'tracks babies' }),
  ];
  it('sorts by name, health and behind', () => {
    expect(filterSort(apps, f()).map((a) => a.name)).toEqual(['a', 'b', 'c']);
    expect(filterSort(apps, f({ sort: 'health' })).map((a) => a.name)).toEqual(['c', 'b', 'a']);
    expect(filterSort(apps, f({ sort: 'behind' }))[0].name).toBe('b');
  });
  it('filters by query, tags (all must match) and health', () => {
    expect(filterSort(apps, f({ query: 'babies' })).map((a) => a.name)).toEqual(['c']);
    expect(filterSort(apps, f({ tags: ['x', 'y'] })).map((a) => a.name)).toEqual(['a']);
    expect(filterSort(apps, f({ health: 'down' })).map((a) => a.name)).toEqual(['b']);
    expect(filterSort(apps, f({ query: 'zzz' }))).toEqual([]);
  });
  it('collects the sorted tag set', () => expect(allTags(apps)).toEqual(['x', 'y']));
});
