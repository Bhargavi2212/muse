// Replay smoke (Phase 3 U11, 07 §9): the replay build, served as the public site is, with every replay file
// answered from the committed fixture (e2e/fixture/replay), so CI needs no export and a local 64 MB replay
// in public/replay never decides the result. Chromium only.
import { defineConfig, devices } from '@playwright/test';

const PORT = 4181;

export default defineConfig({
  testDir: 'e2e',
  timeout: 30_000,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  // the same base path as GitHub Pages (/muse/), so the smoke tests the deployed shape
  use: { baseURL: `http://127.0.0.1:${PORT}/muse/`, trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: `npx vite build --mode replay --outDir dist-e2e && npx vite preview --mode replay --outDir dist-e2e --port ${PORT} --strictPort`,
    url: `http://127.0.0.1:${PORT}/muse/`,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
