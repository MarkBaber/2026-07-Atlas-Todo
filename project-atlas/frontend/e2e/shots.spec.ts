import { test } from '@playwright/test';

// Not part of the default run: ATLAS_SHOTS=1 npx playwright test e2e/shots.spec.ts
const widths = [1440, 390];
for (const scheme of ['light', 'dark'] as const) {
  for (const w of widths) {
    test(`homepage ${w} ${scheme}`, async ({ browser }) => {
      test.skip(!process.env.ATLAS_SHOTS, 'screenshots are generated on demand');
      const ctx = await browser.newContext({ viewport: { width: w, height: w > 600 ? 900 : 844 }, colorScheme: scheme });
      const page = await ctx.newPage();
      await page.goto('/app/');
      await page.getByTestId('app-card').first().waitFor();
      await page.getByTestId('project-card').first().waitFor();
      await page.waitForTimeout(600);
      await page.screenshot({ path: `../docs/screenshots/homepage-${w}-${scheme}.png`, fullPage: true });
      await ctx.close();
    });
  }
}
test('drawer 1440 light', async ({ browser }) => {
  test.skip(!process.env.ATLAS_SHOTS, 'screenshots are generated on demand');
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: 'light' });
  const page = await ctx.newPage();
  await page.goto('/app/');
  await page.getByRole('button', { name: 'Open details for Atlas' }).click();
  await page.getByTestId('app-drawer').waitFor();
  await page.waitForTimeout(500);
  await page.screenshot({ path: '../docs/screenshots/drawer-1440-light.png' });
  await ctx.close();
});

test('extra states', async ({ browser }) => {
  test.skip(!process.env.ATLAS_SHOTS, 'screenshots are generated on demand');
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: 'dark' });
  const page = await ctx.newPage();
  await page.goto('/app/');
  await page.getByTestId('app-card').first().waitFor();
  await page.getByTestId('view-list').click();
  await page.waitForTimeout(300);
  await page.screenshot({ path: '../docs/screenshots/list-1440-dark.png' });
  await page.getByTestId('view-grid').click();
  await page.getByRole('button', { name: 'Open details for Atlas' }).click();
  await page.locator('[data-action="promote"]').click();
  await page.getByTestId('confirm-dialog').waitFor();
  await page.waitForTimeout(300);
  await page.screenshot({ path: '../docs/screenshots/confirm-1440-dark.png' });
  await page.getByTestId('confirm-action').click();
  await page.getByTestId('job-status').filter({ hasText: 'success' }).waitFor();
  await page.screenshot({ path: '../docs/screenshots/job-1440-dark.png' });
  await ctx.close();

  const m = await browser.newContext({ viewport: { width: 390, height: 844 }, colorScheme: 'light' });
  const p2 = await m.newPage();
  await p2.goto('/app/#/p/home-lab-tooling');
  await p2.getByTestId('task-list').waitFor();
  await p2.screenshot({ path: '../docs/screenshots/project-390-light.png' });
  await p2.getByRole('button', { name: 'Document the runbook' }).click();
  await p2.waitForTimeout(400);
  await p2.screenshot({ path: '../docs/screenshots/task-modal-390-light.png' });
  await m.close();
});
