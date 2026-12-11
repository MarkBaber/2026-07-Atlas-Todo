import { defineConfig } from 'vitest/config';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import tailwindcss from '@tailwindcss/vite';
import { fileURLToPath } from 'node:url';

// The SPA lives in spa/ so the legacy vanilla pages in this directory are untouched.
// Built output (dist/) is served by FastAPI under /app/.
export default defineConfig({
  root: fileURLToPath(new URL('./spa', import.meta.url)),
  base: '/app/',
  plugins: [svelte({ configFile: fileURLToPath(new URL('./svelte.config.js', import.meta.url)) }), tailwindcss()],
  build: { outDir: fileURLToPath(new URL('./dist', import.meta.url)), emptyOutDir: true },
  server: { proxy: { '/api': 'http://127.0.0.1:8100' } },
  resolve: {
    alias: { $lib: fileURLToPath(new URL('./spa/src/lib', import.meta.url)) },
    ...(process.env.VITEST ? { conditions: ['browser'] } : {}),
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.ts'],
    setupFiles: ['./src/test-setup.ts'],
    globals: true,
  },
});
