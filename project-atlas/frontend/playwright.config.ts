import { defineConfig } from '@playwright/test';

// Runs against a live uvicorn (SIM_MODE, seeded DB, sim GitLab) started by e2e/serve_e2e.py.
// Build the SPA first: npm run build. Set ATLAS_URL to test an already running server instead.
const port = Number(process.env.ATLAS_E2E_PORT ?? 8100);
export default defineConfig({
  testDir: './e2e',
  outputDir: './test-results',
  reporter: [['list']],
  workers: 1,
  fullyParallel: false,
  use: { baseURL: process.env.ATLAS_URL ?? `http://127.0.0.1:${port}`, browserName: 'chromium' },
  webServer: process.env.ATLAS_URL
    ? undefined
    : {
        command: `uv run --no-project --with-requirements requirements.txt python -B frontend/e2e/serve_e2e.py --port ${port}`,
        cwd: '..',
        url: `http://127.0.0.1:${port}/api/apps`,
        reuseExistingServer: !process.env.CI,
        timeout: 120_000,
        env: { PATH: `${process.env.HOME}/.local/bin:${process.env.PATH}` },
      },
});
