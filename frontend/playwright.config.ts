import { defineConfig, devices } from '@playwright/test';
import { fileURLToPath } from 'node:url';

const frontendUrl = new URL(
  process.env.PLAYWRIGHT_BASE_URL ?? 'http://127.0.0.1:5173'
);
const backendUrl = new URL(
  process.env.PLAYWRIGHT_API_URL ?? 'http://127.0.0.1:8000'
);
const python = process.env.PYTHON ?? 'python';
const repoRoot = fileURLToPath(new URL('..', import.meta.url));
const frontendRoot = fileURLToPath(new URL('.', import.meta.url));

function portFromUrl(url: URL): number {
  return Number(url.port || (url.protocol === 'https:' ? 443 : 80));
}

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: 'html',
  use: {
    baseURL: frontendUrl.origin,
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: [
    {
      name: 'backend',
      command: `"${python}" -m uvicorn inframesh.api.main:app --host ${backendUrl.hostname} --port ${portFromUrl(backendUrl)}`,
      cwd: repoRoot,
      env: { PYTHONPATH: 'src' },
      port: portFromUrl(backendUrl),
      timeout: 120 * 1000,
      reuseExistingServer: !process.env.CI,
    },
    {
      name: 'frontend',
      command: `npm run dev -- --host ${frontendUrl.hostname} --port ${portFromUrl(frontendUrl)}`,
      cwd: frontendRoot,
      env: { VITE_API_PROXY_TARGET: backendUrl.origin },
      port: portFromUrl(frontendUrl),
      timeout: 120 * 1000,
      reuseExistingServer: !process.env.CI,
    },
  ],
});
