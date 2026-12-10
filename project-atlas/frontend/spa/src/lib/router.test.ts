import { describe, it, expect } from 'vitest';
import { parseRoute } from './router';

describe('parseRoute', () => {
  it('parses known routes', () => {
    expect(parseRoute('')).toEqual({ name: 'home' });
    expect(parseRoute('#/settings')).toEqual({ name: 'settings' });
    expect(parseRoute('#/p/my%20app')).toEqual({ name: 'project', slug: 'my app' });
    expect(parseRoute('#/nope')).toEqual({ name: 'notfound' });
  });
});
