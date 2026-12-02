import { defineConfig } from '@playwright/test';

const port = Number(process.env.PORTER_E2E_PORT ?? '8765');
const baseURL = process.env.PORTER_E2E_BASE_URL ?? `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: '.',
  testMatch: '**/*.spec.ts',
  fullyParallel: false,
  reporter: 'list',
  outputDir: '/tmp/porter-playwright-results',
  use: {
    baseURL,
    browserName: 'chromium',
    channel: 'chromium',
    headless: true,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  webServer: {
    command: `cd .. && PATH=/home/agent/venvs/porter/bin:$PATH python -m uvicorn app.main:app --host 127.0.0.1 --port ${port}`,
    url: `${baseURL}/`,
    reuseExistingServer: !process.env.CI,
    timeout: 30000,
    env: {
      PORTER_DB: `/tmp/porter-e2e-${process.pid}.db`,
      PYTHONPATH: '..',
    },
  },
});
