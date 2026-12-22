import { randomUUID } from 'node:crypto'
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { crc32 } from 'node:zlib'
import { expect, type Page } from '@playwright/test'

const FIXTURES = join(dirname(fileURLToPath(import.meta.url)), '../../backend/tests/fixtures')
const PASSWORD = 'senha-so-deste-teste'

/** Zip sem compressão com os repositórios de exemplo do backend. */
export function fixtureZip(...names: string[]) {
  const files: { name: Buffer; data: Buffer }[] = []
  const collect = (folder: string, prefix: string) => {
    for (const entry of readdirSync(folder, { withFileTypes: true })) {
      if (entry.isDirectory()) collect(join(folder, entry.name), `${prefix}${entry.name}/`)
      else
        files.push({ name: Buffer.from(prefix + entry.name), data: readFileSync(join(folder, entry.name)) })
    }
  }
  for (const name of names) collect(join(FIXTURES, name), `${name}/`)
  const locals: Buffer[] = []
  const directory: Buffer[] = []
  let offset = 0
  for (const { name, data } of files) {
    const common = Buffer.alloc(26)
    common.writeUInt16LE(20, 0)
    common.writeUInt16LE(0x21, 8) // data mínima válida: 1980-01-01
    common.writeUInt32LE(crc32(data), 10)
    common.writeUInt32LE(data.length, 14)
    common.writeUInt32LE(data.length, 18)
    common.writeUInt16LE(name.length, 22)
    const local = Buffer.concat([Buffer.from('PK\x03\x04'), common, name, data])
    const tail = Buffer.alloc(14)
    tail.writeUInt32LE(offset, 10)
    directory.push(
      Buffer.concat([Buffer.from('PK\x01\x02'), Buffer.from([20, 0]), common, tail.subarray(0, 14), name]),
    )
    locals.push(local)
    offset += local.length
  }
  const central = Buffer.concat(directory)
  const end = Buffer.alloc(18)
  end.writeUInt16LE(files.length, 4)
  end.writeUInt16LE(files.length, 6)
  end.writeUInt32LE(central.length, 8)
  end.writeUInt32LE(offset, 12)
  return Buffer.concat([...locals, central, Buffer.from('PK\x05\x06'), end])
}

export async function register(page: Page) {
  const email = `${randomUUID()}@example.com`
  await page.goto('/cadastro')
  await page.getByLabel('Nome').fill('Pessoa de teste')
  await page.getByLabel('E-mail').fill(email)
  await page.getByLabel('Senha').fill(PASSWORD)
  await page.getByRole('button', { name: 'Criar conta' }).click()
  await expect(page).toHaveURL('/painel')
  return { email, password: PASSWORD }
}

export async function analyzeFixtures(page: Page, ...names: string[]) {
  await page.getByRole('button', { name: 'Adicionar repositório' }).last().click()
  await page.getByRole('tab', { name: 'Arquivo .zip' }).click()
  await page
    .getByLabel(/Projeto compactado/)
    .setInputFiles({ name: 'exemplo.zip', mimeType: 'application/zip', buffer: fixtureZip(...names) })
  await page.getByRole('button', { name: 'Adicionar e analisar' }).click()
  await expect(page.getByTestId('score')).toBeVisible({ timeout: 45_000 })
}

export const openTab = (page: Page, name: string) =>
  page.getByRole('navigation', { name: 'Seções do repositório' }).getByRole('link', { name }).click()
