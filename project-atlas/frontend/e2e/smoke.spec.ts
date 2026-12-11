import { test, expect } from '@playwright/test';

test('built app loads against a running backend', async ({ page }) => {
  const api = await page.request.get('/api/apps');
  expect(api.ok()).toBeTruthy();
  await page.goto('/app/');
  await expect(page.getByRole('link', { name: 'Atlas', exact: true })).toBeVisible();
  await expect(page.getByTestId('outlet')).toBeVisible();
});

test('root redirects to the SPA and legacy pages stay reachable', async ({ request }) => {
  const r = await request.get('/', { maxRedirects: 0 });
  expect(r.headers()['location']).toContain('/app/');
  expect((await request.get('/apps.html')).ok()).toBeTruthy();
  expect((await request.get('/index.html')).ok()).toBeTruthy();
});
