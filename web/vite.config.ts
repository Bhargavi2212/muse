// 07 §7: Vite + React + Tailwind. `npm run dev` talks to `backlog serve` (127.0.0.1:8000);
// `npm run build:replay` (mode "replay") builds the static replay site that reads public/replay/.
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

// GitHub Pages serves the replay under /<repo>/ (U1); REPLAY_BASE overrides (e.g. '/' for another host)
const REPLAY_BASE = process.env.REPLAY_BASE ?? '/muse/';

export default defineConfig(({ mode }) => ({
  base: mode === 'replay' ? REPLAY_BASE : '/',
  publicDir: mode === 'replay' ? 'public' : false, // public/ holds only the replay data
  plugins: [react(), tailwindcss()],
  server: { host: '127.0.0.1', port: 5173, strictPort: true },
  build: { outDir: 'dist', sourcemap: mode !== 'replay' }, // the public replay ships no source maps
  test: {
    // Node 26: vitest's default thread/fork pools fail to start a suite ('config' of undefined); vm threads work
    pool: 'vmThreads',
    environment: 'jsdom',
    globals: true,
    setupFiles: ['src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
  },
}));
