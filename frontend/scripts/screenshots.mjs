// Gera as capturas do README a partir de uma instalação em execução e falha se o navegador registrar erros.
//   node scripts/screenshots.mjs http://127.0.0.1:8080 https://github.com/pallets/flask
import { randomUUID } from 'node:crypto'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '@playwright/test'

const [base = 'http://127.0.0.1:8080', source = 'https://github.com/pallets/flask'] = process.argv.slice(2)
const output = join(dirname(fileURLToPath(import.meta.url)), '../../docs/images')
const browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL })
const page = await browser.newPage({ baseURL: base, viewport: { width: 1440, height: 900 }, locale: 'pt-BR' })
const problems = []
page.on('console', (m) => m.type() === 'error' && !m.text().includes('401') && problems.push(m.text()))
page.on('pageerror', (e) => problems.push(e.message))
const shot = async (name) => {
  await page.waitForTimeout(1500)
  await page.screenshot({ path: join(output, `${name}.png`) })
}
const tab = (name) =>
  page.getByRole('navigation', { name: 'Seções do repositório' }).getByRole('link', { name }).click()

await page.goto('/')
await shot('inicio')
await page.goto('/cadastro')
await page.getByLabel('Nome').fill('Pessoa de exemplo')
await page.getByLabel('E-mail').fill(`${randomUUID().slice(0, 8)}@example.com`)
await page.getByLabel('Senha').fill(randomUUID())
await page.getByRole('button', { name: 'Criar conta' }).click()
await page.getByRole('button', { name: 'Adicionar repositório' }).last().click()
await page.getByLabel(/Endereço do repositório/).fill(source)
await page.getByRole('button', { name: 'Adicionar e analisar' }).click()
await page.getByTestId('score').waitFor({ timeout: 180_000 })
await shot('visao-geral')
await tab('Achados')
await page.locator('main li button[aria-expanded]').first().click()
await shot('achados')
await tab('Arquitetura')
await page.getByLabel('Buscar no grafo').fill('app.py')
await page.keyboard.press('Enter')
await shot('arquitetura')
await tab('Chat')
await page.getByLabel('Sua pergunta').fill('Como os erros são tratados?')
await page.keyboard.press('Enter')
await page.getByText('Trechos encontrados').waitFor()
await shot('chat')
const download = page.waitForEvent('download')
await page.getByRole('button', { name: 'Relatório' }).click()
await page.getByRole('menuitem', { name: 'Baixar PDF' }).click()
const report = await download
if (process.env.REPORT_PATH) await report.saveAs(process.env.REPORT_PATH)
await browser.close()
if (problems.length) {
  console.error(problems)
  process.exit(1)
}
console.log('capturas salvas, sem erros no navegador')
