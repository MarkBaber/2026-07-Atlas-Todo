import { defineConfig } from '@playwright/test';

// Smoke test runs against a live backend serving the built app (see e2e/smoke.spec.ts).
// Start one with: uvicorn --factory backend.main:create_app --port 8100 (from project-atlas/).
export default defineConfig({
  testDir: './e2e',
  outputDir: './test-results',
  reporter: [['list']],
  use: { baseURL: process.env.ATLAS_URL ?? 'http://127.0.0.1:8100', browserName: 'chromium' },
});
