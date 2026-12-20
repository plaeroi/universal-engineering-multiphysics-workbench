import { defineConfig } from '@playwright/test';
export default defineConfig({ testDir: './tests', timeout: 120000, retries: 0, use: { baseURL: process.env.UEMW_BASE_URL ?? 'http://127.0.0.1:5173', headless: true, viewport: { width: 1512, height: 982 }, screenshot: 'only-on-failure' }, reporter: [['list'], ['json', { outputFile: 'test-results/results.json' }]] });
