import { ArrowRight, FileCode2, Moon, Sun } from 'lucide-react'
import { useEffect, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import { IssueCard } from '@/components/issue-card'
import { Logo } from '@/components/misc'
import { ScoreRuler } from '@/components/score'
import { Spectrum, type SpectrumFile } from '@/components/spectrum'
import { Button } from '@/components/ui/button'
import raw from '@/demo/codesense.json'
import { number, percent } from '@/lib/format'
import { useMe } from '@/lib/queries'
import { toggleTheme, useTheme } from '@/lib/theme'
import type { CategoryScore, Issue } from '@/lib/types'
import { cn } from '@/lib/utils'

/** Resultado real do motor sobre o próprio CodeSense; ver backend/scripts/export_demo.py. */
const demo = raw as unknown as {
  score: number
  grade: string
  sloc: number
  findings: number
  tools: string[]
  categories: (CategoryScore & { decay: number })[]
  files: SpectrumFile[]
  finding: Omit<Issue, 'id' | 'is_new'> | null
  imports: { source: string; target: string; count: number }[]
  search: { question: string; hits: { path: string; start_line: number; end_line: number; symbol: string }[] }
}

function Section({
  id,
  title,
  lead,
  children,
  wide,
}: {
  id?: string
  title: string
  lead: ReactNode
  children: ReactNode
  wide?: boolean
}) {
  return (
    <section
      id={id}
      className={cn(
        'scroll-mt-8 border-t py-16 sm:py-24',
        !wide && 'grid items-start gap-x-16 gap-y-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]',
      )}
    >
      <div className={cn('max-w-xl', wide && 'mb-10')}>
        <h2 className="text-3xl leading-tight font-semibold sm:text-4xl">{title}</h2>
        <div className="mt-4 space-y-3 text-[17px] leading-relaxed text-soft">{lead}</div>
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  )
}

function DependencyMatrix() {
  const root = 'backend/app/'
  const links = demo.imports.filter((i) => i.source.startsWith(root) && i.target.startsWith(root))
  const names = [...new Set(links.flatMap((l) => [l.source, l.target]))]
  const weight = (name: string) =>
    links.filter((l) => l.source === name).length - links.filter((l) => l.target === name).length
  names.sort((a, b) => weight(b) - weight(a))
  const short = (name: string) => name.slice(root.length)
  const count = (source: string, target: string) =>
    links.find((l) => l.source === source && l.target === target)?.count ?? 0
  const max = Math.max(...links.map((l) => l.count))
  return (
    <div className="overflow-x-auto">
      <table className="border-separate border-spacing-1 text-[13px]">
        <caption className="mb-4 max-w-md caption-top text-left leading-relaxed text-faint">
          Pastas do backend do CodeSense. Cada célula conta quantas vezes a pasta da linha importa a da
          coluna.
        </caption>
        <thead>
          <tr>
            <td />
            {names.map((n) => (
              <th key={n} scope="col" className="h-24 align-bottom font-mono text-xs font-normal text-soft">
                <span className="inline-block [writing-mode:vertical-rl] rotate-180">{short(n)}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {names.map((source) => (
            <tr key={source}>
              <th scope="row" className="pr-3 text-right font-mono text-xs font-normal text-soft">
                {short(source)}
              </th>
              {names.map((target) => {
                const n = count(source, target)
                return (
                  <td
                    key={target}
                    className="size-9 rounded-md text-center tabular-nums sm:size-11"
                    aria-label={n ? undefined : 'nenhuma'}
                    style={{
                      background: n
                        ? `color-mix(in srgb, var(--violet-fill) ${25 + (n / max) * 75}%, var(--surface))`
                        : source === target
                          ? 'var(--raised)'
                          : 'var(--surface)',
                      color: n / max > 0.4 ? '#fff' : 'var(--ink)',
                    }}
                  >
                    {n || ''}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const TOOLS = [
  ['Tree-sitter', 'lê a estrutura de Python, JavaScript e TypeScript'],
  ['Radon', 'mede complexidade e manutenibilidade em Python'],
  ['Ruff', 'aponta lint e más práticas em Python'],
  ['Semgrep', 'procura falhas de segurança com regras próprias, sem rede'],
  ['FastAPI e Celery', 'servem a API e rodam as análises em segundo plano'],
  ['PostgreSQL e Redis', 'guardam resultados, sessões e filas'],
  ['React Flow', 'desenha o mapa de dependências'],
  ['Claude ou API compatível com a da OpenAI', 'escreve a revisão e o chat, se você configurar'],
]

export function Landing() {
  const me = useMe()
  const theme = useTheme()
  const { hash } = useLocation()
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [hash])
  const signedIn = !!me.data
  const start = (
    <Button asChild size="lg">
      <Link to={signedIn ? '/painel' : '/cadastro'}>
        {signedIn ? 'Abrir painel' : 'Analisar um repositório'} <ArrowRight />
      </Link>
    </Button>
  )
  return (
    <div className="mx-auto max-w-[1240px] px-5 sm:px-10">
      <header className="flex items-center justify-between py-5">
        <Logo />
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon"
            onClick={toggleTheme}
            aria-label={theme === 'dark' ? 'Usar tema claro' : 'Usar tema escuro'}
          >
            {theme === 'dark' ? <Sun /> : <Moon />}
          </Button>
          <Button asChild variant="ghost">
            <Link to={signedIn ? '/painel' : '/entrar'}>{signedIn ? 'Painel' : 'Entrar'}</Link>
          </Button>
        </div>
      </header>
      <main>
        <section className="pt-12 pb-16 sm:pt-20 sm:pb-24">
          <div className="grid items-end gap-x-16 gap-y-8 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
            <h1 className="text-[44px] leading-[1.03] font-semibold tracking-[-0.045em] sm:text-7xl">
              Quão saudável é este código?
            </h1>
            <div>
              <p className="max-w-md text-lg leading-relaxed text-soft">
                O CodeSense lê um repositório inteiro, dá uma nota que você consegue conferir e mostra, linha
                por linha, o que melhorar primeiro.
              </p>
              <div className="mt-7 flex flex-wrap gap-3">
                {start}
                <Button asChild size="lg" variant="ghost">
                  <a href="#nota">Ver como a nota é feita</a>
                </Button>
              </div>
            </div>
          </div>
          <Spectrum files={demo.files} animate className="mt-14 sm:mt-20" />
          <p className="mt-4 max-w-2xl text-sm leading-relaxed text-soft">
            Este é o código do próprio CodeSense, analisado por ele mesmo: {demo.files.length} arquivos,{' '}
            {number(demo.sloc)} linhas e {demo.findings} achados. Passe o mouse ou toque para ver cada
            arquivo.
          </p>
        </section>

        <Section
          id="nota"
          wide
          title="Uma nota com a conta aberta"
          lead={
            <p>
              Seis medidas entram na nota, cada uma com peso fixo. Quando uma medida não se aplica ao projeto,
              o peso dela é redistribuído entre as outras.
            </p>
          }
        >
          <div className="grid gap-x-16 gap-y-10 lg:grid-cols-[260px_minmax(0,1fr)]">
            <div>
              <ScoreRuler score={demo.score} grade={demo.grade} />
              <p className="mt-6 text-sm leading-relaxed text-faint">
                Cada medida vira nota por{' '}
                <span className="font-mono text-[13px] whitespace-nowrap text-soft">100 × e^(−k × x)</span>:
                zero problemas dá 100, e cada problema a mais pesa um pouco menos que o anterior.
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] text-sm">
                <thead className="text-left text-[13px] text-faint">
                  <tr>
                    <th className="pb-3 font-normal">Medida (x)</th>
                    <th className="pb-3 pl-4 text-right font-normal">Peso</th>
                    <th className="pb-3 pl-4 text-right font-normal">k</th>
                    <th className="pb-3 pl-4 text-right font-normal">Nota</th>
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {demo.categories.map((c) => (
                    <tr key={c.key} className="border-t align-top">
                      <td className="py-3">
                        <span className="font-medium">{c.label}</span>
                        <span className="block text-[13px] text-faint">{c.measure}</span>
                      </td>
                      <td className="py-3 pl-4 text-right">{percent(c.weight)}</td>
                      <td className="py-3 pl-4 text-right">{String(c.decay).replace('.', ',')}</td>
                      <td className="py-3 pl-4 text-right font-semibold">{number(c.score)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </Section>

        {demo.finding && (
          <Section
            title="Todo achado aponta para uma linha"
            lead={
              <>
                <p>
                  Arquivo, linha, trecho, regra e grau de confiança, com o que fazer a respeito. Ferramentas
                  diferentes que apontam o mesmo problema contam uma vez só.
                </p>
                <p>Este é o achado mais grave do nosso próprio código.</p>
              </>
            }
          >
            <ul className="overflow-hidden rounded-2xl border bg-surface">
              <IssueCard initiallyOpen issue={{ ...demo.finding, id: 0, is_new: false }} />
            </ul>
          </Section>
        )}

        <Section
          title="A arquitetura que existe, não a do diagrama"
          lead={
            <>
              <p>
                As dependências saem dos imports do código. No produto, o mapa é navegável: busque um arquivo,
                veja quem depende dele e isole os ciclos.
              </p>
              <p>Aqui, as mesmas ligações em forma de tabela.</p>
            </>
          }
        >
          <DependencyMatrix />
        </Section>

        <Section
          title="Pergunte e confira a fonte"
          lead={
            <>
              <p>
                O chat procura no código antes de responder e cita os trechos que usou. Se o repositório não
                sustenta a resposta, ele diz.
              </p>
              <p>Sem uma chave de IA, a busca continua funcionando e mostra os trechos.</p>
            </>
          }
        >
          <div className="space-y-4">
            <p className="ml-auto w-fit rounded-2xl rounded-br-md bg-raised px-4 py-2.5">
              {demo.search.question}
            </p>
            <p className="text-[13px] text-faint">Trechos que a busca local encontrou no CodeSense</p>
            <ul className="space-y-2">
              {demo.search.hits.map((hit) => (
                <li
                  key={`${hit.path}${hit.start_line}`}
                  className="flex items-center gap-3 rounded-lg border bg-surface px-4 py-3 text-[13px]"
                >
                  <FileCode2 className="size-4 shrink-0 text-violet-ink" />
                  <span className="min-w-0">
                    <span className="block font-mono font-medium">{hit.symbol}</span>
                    <span className="block font-mono text-xs break-all text-faint">
                      {hit.path}:{hit.start_line}-{hit.end_line}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </Section>

        <Section
          title="O que é medido e o que é opinião da IA"
          lead={
            <p>
              A nota e os achados vêm só de ferramentas: o mesmo código produz sempre o mesmo resultado. A IA
              entra depois, para priorizar e explicar.
            </p>
          }
        >
          <dl className="grid gap-x-10 gap-y-8 sm:grid-cols-2">
            {[
              [
                'A IA não cria achados',
                'Arquivo, linha e evidência vêm da análise. Itens da IA que citam algo inexistente são descartados.',
              ],
              [
                'Seu código não é executado',
                'Nada de instalar dependências ou rodar scripts do repositório. Os arquivos são lidos em um processo isolado e apagados no fim.',
              ],
              [
                'Segredos ficam de fora',
                'Senhas e chaves encontradas são mascaradas nos resultados, nos relatórios e no que vai para a IA.',
              ],
              [
                'Limitações à mostra',
                'Cada análise lista as ferramentas que rodaram, as que falharam e o que não foi coberto.',
              ],
            ].map(([title, text]) => (
              <div key={title}>
                <dt className="font-semibold">{title}</dt>
                <dd className="mt-1.5 text-[15px] leading-relaxed text-soft">{text}</dd>
              </div>
            ))}
          </dl>
        </Section>

        <Section
          title="Feito com ferramentas abertas"
          lead={<p>Você pode rodar tudo na sua máquina com Docker Compose.</p>}
        >
          <dl className="divide-y">
            {TOOLS.map(([name, use]) => (
              <div key={name} className="grid gap-x-6 py-3 text-[15px] first:pt-0 sm:grid-cols-[220px_1fr]">
                <dt className="font-medium">{name}</dt>
                <dd className="text-soft">{use}</dd>
              </div>
            ))}
          </dl>
        </Section>

        <section className="flex flex-wrap items-center justify-between gap-6 border-t py-16 sm:py-20">
          <h2 className="max-w-lg text-3xl leading-tight font-semibold sm:text-4xl">
            Veja o espectro do seu projeto
          </h2>
          {start}
        </section>
      </main>
      <footer className="border-t py-8 text-sm text-faint">
        CodeSense, análise de repositórios em Python, JavaScript e TypeScript
      </footer>
    </div>
  )
}
