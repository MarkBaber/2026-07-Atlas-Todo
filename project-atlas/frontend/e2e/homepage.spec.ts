import { test, expect } from '@playwright/test';

test.describe('catalogue', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/app/');
    await expect(page.getByTestId('app-card')).toHaveCount(3);
  });

  test('renders cards with hero, tags, features, health, sha and behind-main', async ({ page }) => {
    const atlas = page.locator('[data-app="atlas"]');
    await expect(atlas.getByRole('heading', { name: 'Atlas' })).toBeVisible();
    await expect(atlas.locator('img')).toBeVisible();
    await expect(atlas.getByText('homelab', { exact: true })).toBeVisible();
    await expect(atlas.getByTestId('deployed-sha')).toHaveText('41b2c3d4');
    await expect(atlas.getByTestId('behind')).toHaveText('2 behind main');
    await expect(atlas.getByTestId('pipeline-status')).toContainText('success');
    await expect(atlas.getByTestId('health-dot')).toHaveAttribute('data-health', 'up');
    await expect(page.locator('[data-app="cradle"]').getByTestId('health-dot')).toHaveAttribute('data-health', 'down');
    // up to 4 feature chips and a +N more popover
    await expect(atlas.getByRole('list', { name: /Features of/ }).locator('li')).toHaveCount(5);
    await atlas.getByRole('button', { name: /more features/ }).click();
    await expect(page.getByText('XP, streaks and badges for completed work')).toBeVisible();
    // no image_url -> generated gradient with the initial
    await expect(page.locator('[data-app="foundry"]').getByTestId('hero-fallback')).toContainText('F');
  });

  test('search, tag and health filters, sort and view toggle', async ({ page }) => {
    const cards = page.getByTestId('app-card');
    await page.getByTestId('search').fill('tracker');
    await expect(cards).toHaveCount(1);
    await expect(page.getByTestId('result-count')).toHaveText('1 of 3 apps');
    await page.getByTestId('search').fill('zzzz');
    await expect(page.getByTestId('no-matches')).toBeVisible();
    await page.getByRole('button', { name: 'Clear filters' }).click();
    await expect(cards).toHaveCount(3);
    await page.getByTestId('tag-homelab').click();
    await expect(cards).toHaveCount(1);
    await expect(page.locator('[data-app="atlas"]')).toBeVisible();
    await page.getByTestId('tag-homelab').click();
    await page.getByTestId('health-down').click();
    await expect(cards).toHaveCount(1);
    await expect(page.locator('[data-app="cradle"]')).toBeVisible();
    await page.getByTestId('health-all').click();
    await page.getByTestId('sort').selectOption('health');
    await expect(cards.first()).toHaveAttribute('data-app', 'cradle'); // worst health first
    await page.getByTestId('view-list').click();
    await expect(cards.first()).toHaveAttribute('data-view', 'list');
    await page.getByTestId('view-grid').click();
    await page.keyboard.press('/');
    await expect(page.getByTestId('search')).toBeFocused();
  });

  test('detail drawer shows all features, history and actions', async ({ page }) => {
    await page.getByRole('button', { name: 'Open details for Atlas' }).click();
    const drawer = page.getByTestId('app-drawer');
    await expect(drawer).toBeVisible();
    await expect(drawer.getByTestId('drawer-features').locator('li')).toHaveCount(6);
    await expect(drawer.getByTestId('drawer-history').locator('li')).toHaveCount(4);
    await expect(drawer.locator('[data-action="promote"]')).toBeEnabled();
    await expect(drawer.locator('[data-action="rollback"]')).toBeEnabled();
    await page.keyboard.press('Escape');
    await expect(drawer).toBeHidden();
  });

  test('keyboard navigation moves focus between cards', async ({ page }) => {
    const first = page.getByRole('button', { name: 'Open details for Atlas' });
    await first.focus();
    await page.keyboard.press('ArrowRight');
    await expect(page.getByRole('button', { name: 'Open details for CRADLE' })).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page.getByTestId('app-drawer')).toBeVisible();
  });
});

test('theme toggle cycles system, light, dark and persists', async ({ page }) => {
  await page.goto('/app/');
  const toggle = page.getByTestId('theme-toggle');
  await toggle.click(); // light
  await expect(page.locator('html')).not.toHaveClass(/dark/);
  await toggle.click(); // dark
  await expect(page.locator('html')).toHaveClass(/dark/);
  await page.reload();
  await expect(page.locator('html')).toHaveClass(/dark/);
  expect(await page.evaluate(() => localStorage.getItem('atlas-theme'))).toBe('dark');
});

test('prefers-color-scheme drives the default theme', async ({ browser }) => {
  const ctx = await browser.newContext({ colorScheme: 'dark' });
  const page = await ctx.newPage();
  await page.goto('/app/');
  await expect(page.locator('html')).toHaveClass(/dark/);
  await ctx.close();
});

test('promote asks for confirmation, then follows the GitLab job to completion', async ({ page }) => {
  await page.goto('/app/');
  await page.getByRole('button', { name: 'Open details for Atlas' }).click();
  await page.locator('[data-app-drawer], [data-testid=app-drawer]').locator('[data-action="promote"]').click();
  const dialog = page.getByTestId('confirm-dialog');
  await expect(dialog.getByText('Promote atlas to 00000000?')).toBeVisible();
  await dialog.getByRole('button', { name: 'Cancel' }).click();
  await expect(page.getByTestId('job-panel')).toHaveCount(0);

  await page.locator('[data-action="promote"]').click();
  await page.getByTestId('confirm-action').click();
  const panel = page.getByTestId('job-panel');
  await expect(panel).toBeVisible();
  await expect(panel.getByTestId('job-status')).toHaveText('success', { timeout: 15_000 });
  await expect(panel.getByTestId('job-link')).toBeVisible();
  await expect(page.getByTestId('toast').first()).toContainText('promote atlas: success');
  await panel.getByTestId('job-close').click();
});

test('logs action runs without confirmation', async ({ page }) => {
  await page.goto('/app/');
  await page.getByRole('button', { name: 'Open details for CRADLE' }).click();
  await page.locator('[data-action="logs"]').click();
  await expect(page.getByTestId('confirm-dialog')).toHaveCount(0);
  await expect(page.getByTestId('job-status')).toHaveText('success', { timeout: 15_000 });
});

test('projects section shows progress rings and streak', async ({ page }) => {
  await page.goto('/app/');
  const cards = page.getByTestId('project-card');
  await expect(cards).toHaveCount(3);
  await expect(cards.filter({ hasText: 'Garden Planner' }).getByTestId('progress-ring')).toHaveAttribute('aria-label', '100 percent complete');
  await expect(cards.first()).toContainText('Streak');
});

test('run with Claude: clarify question, answer, resume to done', async ({ page }) => {
  await page.goto('/app/#/p/home-lab-tooling');
  await expect(page.getByTestId('task-list')).toBeVisible();
  await page.getByRole('button', { name: 'Write the migration plan' }).click();
  await page.getByTestId('run-start').click();
  await expect(page.getByTestId('run-question')).toHaveText('Which environment should the plan target?');
  await page.getByRole('button', { name: 'staging' }).click();
  await expect(page.locator('#run-answer')).toHaveValue('staging');
  await page.getByRole('button', { name: 'Send answer' }).click();
  await expect(page.getByTestId('run-summary')).toHaveText('Plan ready for staging.', { timeout: 15_000 });
  await expect(page.getByTestId('run-state')).toContainText('done');
});

test('complete a task from the project list', async ({ page }) => {
  await page.goto('/app/#/p/home-lab-tooling');
  const row = page.getByRole('listitem').filter({ hasText: 'Tidy the compose files' });
  await row.getByTestId('task-complete').click();
  await expect(row.getByText('done', { exact: true })).toBeVisible();
  await expect(row.getByTestId('task-complete')).toHaveCount(0);
});

test('settings and achievements routes', async ({ page }) => {
  await page.goto('/app/#/settings');
  await expect(page.locator('#pref-token-budget')).toHaveValue(/\d+/);
  await page.locator('#pref-token-budget').fill('2000000');
  await page.getByRole('button', { name: 'Save settings' }).click();
  await expect(page.getByTestId('prefs-status')).toHaveText('Saved');
  await page.locator('#correction-delta').fill('0');
  await page.locator('#correction-reason').fill('x');
  await page.getByRole('button', { name: 'Add correction' }).click();
  await expect(page.getByTestId('settings-error')).toContainText('non-zero');
  await page.goto('/app/#/achievements');
  await expect(page.getByRole('heading', { name: 'Achievements' })).toBeVisible();
});
