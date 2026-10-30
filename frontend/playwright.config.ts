import { defineConfig } from '@playwright/test';
import { fileURLToPath } from 'node:url';

const baseURL = process.env.CSE_BROWSER_URL || 'http://127.0.0.1:8612';
export default defineConfig({
  testDir: './tests',
  timeout: 300_000,
  expect: { timeout: 10_000 },
  workers: 1,
  use: {
    baseURL,
    headless: true,
    launchOptions: process.env.CSE_CHROMIUM_PATH ? {
      executablePath: process.env.CSE_CHROMIUM_PATH,
      args: ['--no-sandbox'],
    } : {},
  },
  webServer: process.env.CSE_BROWSER_URL ? undefined : {
    command: '.venv/bin/python -m cse.web --port 8612',
    cwd: fileURLToPath(new URL('..', import.meta.url)),
    url: baseURL,
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  },
});
