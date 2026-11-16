import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: 'html',
  use: {
    baseURL: 'http://127.0.0.1:5173',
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
      command: 'C:\\Users\\aryan\\AppData\\Local\\Programs\\Python\\Python312\\python.exe -m uvicorn inframesh.api.main:app --host 127.0.0.1 --port 8000',
      cwd: 'C:\\projects\\InfraMesh',
      env: { PYTHONPATH: 'src' },
      port: 8000,
      timeout: 120 * 1000,
      reuseExistingServer: !process.env.CI,
    },
    {
      name: 'frontend',
      command: 'npm run dev',
      cwd: 'C:\\projects\\InfraMesh\\frontend',
      port: 5173,
      timeout: 120 * 1000,
      reuseExistingServer: !process.env.CI,
    },
  ],
});
