import { test, expect } from '@playwright/test';

test('built app loads against a running backend', async ({ page }) => {
  const api = await page.request.get('/api/apps');
  expect(api.ok()).toBeTruthy();
  await page.goto('/app/');
  await expect(page.getByRole('link', { name: 'Atlas' })).toBeVisible();
  await expect(page.getByTestId('outlet')).toBeVisible();
  await page.screenshot({ path: 'test-results/smoke.png', fullPage: true });
});

test('legacy landing still redirects', async ({ request }) => {
  const r = await request.get('/', { maxRedirects: 0 });
  expect(r.headers()['location']).toContain('/apps.html');
});
