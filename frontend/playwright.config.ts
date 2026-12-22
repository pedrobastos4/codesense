import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig, devices } from '@playwright/test'

// Backend, banco e arquivos próprios do teste: nada toca o ambiente de desenvolvimento.
const API = 8765
const WEB = 5175
const AI = 8766
process.env.CODESENSE_E2E_DIR ??= mkdtempSync(join(tmpdir(), 'codesense-e2e-'))
const data = process.env.CODESENSE_E2E_DIR.replaceAll('\\', '/')
const python = process.env.CODESENSE_PYTHON ?? 'python'

export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 2,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: { baseURL: `http://127.0.0.1:${WEB}`, locale: 'pt-BR', trace: 'retain-on-failure' },
  projects: [
    // PLAYWRIGHT_CHANNEL=chrome usa o navegador já instalado, sem baixar o Chromium.
    { name: 'desktop', use: { ...devices['Desktop Chrome'], channel: process.env.PLAYWRIGHT_CHANNEL } },
  ],
  webServer: [
    { command: `node e2e/fake-ai.mjs ${AI}`, port: AI },
    {
      command: `${python} -m alembic upgrade head && ${python} -m uvicorn app.main:app --port ${API}`,
      cwd: '../backend',
      url: `http://127.0.0.1:${API}/api/health`,
      env: {
        CODESENSE_ENVIRONMENT: 'test',
        CODESENSE_DATABASE_URL: `sqlite:///${data}/e2e.db`,
        CODESENSE_DATA_DIR: `${data}/files`,
        CODESENSE_REDIS_URL: '',
        CODESENSE_TASK_MODE: 'thread',
        CODESENSE_AI_ALLOW_PRIVATE_ENDPOINTS: 'true',
        CODESENSE_AI_PROVIDER: 'none',
      },
    },
    {
      // A versão compilada, igual à que vai para produção.
      command: `node node_modules/vite/bin/vite.js build && node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port ${WEB} --strictPort`,
      port: WEB,
      env: { CODESENSE_API: `http://127.0.0.1:${API}` },
    },
  ],
})
