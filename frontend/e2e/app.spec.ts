import { expect, test } from '@playwright/test'
import { analyzeFixtures, openTab, register } from './helpers'

test('visitante conhece o produto, cria conta, sai e entra de novo', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Quão saudável é este código?')
  await page.getByRole('link', { name: 'Analisar um repositório' }).first().click()
  const account = await register(page)
  await page.getByRole('button', { name: 'Sair' }).click()
  await page.goto('/configuracoes')
  await expect(page).toHaveURL('/entrar')
  await page.getByLabel('E-mail').fill(account.email)
  await page.getByLabel('Senha').fill(account.password)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page).toHaveURL('/configuracoes')
})

test('analisa um projeto enviado e percorre resultados, grafo, chat e relatório', async ({ page }) => {
  await register(page)
  await analyzeFixtures(page, 'cycles', 'security', 'complex')

  await openTab(page, 'Achados')
  await page.getByLabel('Buscar achados').fill('shell')
  const finding = page.getByRole('button', { name: /shell/i }).first()
  await finding.click()
  await expect(page.getByText('O que fazer:')).toBeVisible()
  await expect(page).toHaveURL(/search=shell/)

  await openTab(page, 'Arquitetura')
  await page.getByLabel('Só ciclos').check()
  await page.locator('.react-flow__node', { hasText: 'cart.py' }).click()
  await expect(page.getByRole('complementary', { name: 'Detalhes' })).toContainText('Dependência circular')

  await openTab(page, 'Chat')
  await page.getByLabel('Sua pergunta').fill('Quais módulos dependem de cart.py?')
  await page.keyboard.press('Enter')
  await expect(page.getByText('Trechos encontrados')).toBeVisible()
  await expect(page.getByText('cycles/shop/cart.py', { exact: false }).first()).toBeVisible()

  for (const [format, label] of [
    ['pdf', 'Baixar PDF'],
    ['json', 'Baixar JSON'],
  ]) {
    await page.getByRole('button', { name: 'Relatório' }).click()
    const download = page.waitForEvent('download')
    await page.getByRole('menuitem', { name: label }).click()
    expect((await download).suggestedFilename()).toMatch(new RegExp(`\\.${format}$`))
  }
})

test('com um provedor de IA, gera revisão ligada às evidências e responde no chat', async ({ page }) => {
  await register(page)
  await analyzeFixtures(page, 'security')
  const repository = page.url()
  await page.getByRole('link', { name: 'Configurações' }).click()
  await page.getByLabel(/^Provedor/).selectOption('openai_compatible')
  await page.getByLabel(/^Modelo/).fill('modelo-simulado')
  await page.getByLabel(/^Endereço da API/).fill('http://127.0.0.1:8766/v1')
  await page.getByLabel(/^Chave de API/).fill('chave-de-mentira')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await page.getByRole('button', { name: 'Testar provedor salvo' }).click()
  await expect(page.getByText('modelo-simulado respondeu')).toBeVisible()

  await page.goto(`${repository}/revisao`)
  await page.getByRole('button', { name: 'Gerar revisão' }).click()
  await expect(page.getByRole('heading', { name: '1. Resolva primeiro o achado mais grave' })).toBeVisible()
  await expect(page.getByText('1 item descartado por citar algo que não existe')).toBeVisible()
  await expect(page.getByText(/Evidência, detectada por/)).toBeVisible()

  await openTab(page, 'Chat')
  await page.getByLabel('Sua pergunta').fill('Onde o comando do sistema é executado?')
  await page.keyboard.press('Enter')
  await expect(page.getByText('Resposta simulada para 1 mensagem [S1].')).toBeVisible()
  await expect(page.getByText('Fontes', { exact: true })).toBeVisible()
})

test('exclui um repositório só depois de confirmar', async ({ page }) => {
  await register(page)
  await analyzeFixtures(page, 'clean')
  await page.getByRole('button', { name: 'Mais ações' }).click()
  await page.getByRole('menuitem', { name: 'Excluir repositório' }).click()
  await page.getByRole('button', { name: 'Excluir repositório' }).click()
  await expect(page).toHaveURL('/painel')
  await expect(page.getByRole('heading', { name: 'Comece por um repositório' })).toBeVisible()
})

test('uma conta não enxerga o repositório de outra', async ({ page, browser }) => {
  await register(page)
  await analyzeFixtures(page, 'clean')
  const other = await browser.newContext()
  const stranger = await other.newPage()
  await register(stranger)
  await stranger.goto(page.url())
  await expect(stranger.getByRole('alert')).toContainText('Não foi possível carregar')
  await other.close()
})

test('no celular, nenhuma tela principal estoura a largura', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  const fits = async () =>
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  await page.goto('/')
  await fits()
  await register(page)
  await analyzeFixtures(page, 'complex')
  await fits()
  for (const name of ['Achados', 'Arquitetura', 'Revisão com IA', 'Chat']) {
    await openTab(page, name)
    await fits()
  }
})
