import { describe, expect, it } from 'vitest'
import { buildGraph, layoutGraph, MAX_NODES, type GraphFilters } from './graph'
import type { Architecture, DependencyEdge, FileInfo } from './types'

const file = (path: string, extra: Partial<FileInfo> = {}) =>
  ({
    path,
    sloc: 10,
    issue_count: 0,
    worst_severity: null,
    is_test: false,
    in_cycle: false,
    is_hub: false,
    ...extra,
  }) as FileInfo
const edge = (source: string, target: string, extra: Partial<DependencyEdge> = {}): DependencyEdge => ({
  source,
  target,
  line: 1,
  statement: '',
  type_only: false,
  deferred: false,
  ...extra,
})
const base: GraphFilters = {
  level: 'file',
  directory: null,
  onlyCycles: false,
  hideTests: false,
  hideTypeOnly: false,
  hideIsolated: false,
}
const data: Architecture = {
  modules: [
    file('api/a.py', { in_cycle: true, issue_count: 1, worst_severity: 'low' }),
    file('api/b.py', { in_cycle: true, issue_count: 2, worst_severity: 'high' }),
    file('core/c.py'),
    file('core/alone.py'),
    file('tests/test_a.py', { is_test: true }),
  ],
  edges: [
    edge('api/a.py', 'api/b.py'),
    edge('api/b.py', 'api/a.py'),
    edge('api/a.py', 'core/c.py', { type_only: true }),
    edge('tests/test_a.py', 'api/a.py'),
  ],
  cycles: [['api/a.py', 'api/b.py']],
}
const ids = (filters: Partial<GraphFilters>) =>
  buildGraph(data, { ...base, ...filters })
    .nodes.map((n) => n.id)
    .sort()

describe('buildGraph', () => {
  it('agrupa por diretório, soma métricas e mantém a pior severidade', () => {
    const graph = buildGraph(data, { ...base, level: 'directory' })
    const api = graph.nodes.find((n) => n.id === 'api')!
    expect(api).toMatchObject({ sloc: 20, issues: 3, worst: 'high', inCycle: true })
    expect(graph.edges.map((e) => e.id).sort()).toEqual(['api→core', 'tests→api'])
  })
  it('aplica os filtros', () => {
    expect(ids({ onlyCycles: true })).toEqual(['api/a.py', 'api/b.py'])
    expect(ids({ hideTests: true, hideIsolated: true })).toEqual(['api/a.py', 'api/b.py', 'core/c.py'])
    expect(ids({ hideTests: true, hideIsolated: true, hideTypeOnly: true })).toEqual(['api/a.py', 'api/b.py'])
  })
  it('mostra os vizinhos diretos do diretório aberto', () => {
    expect(ids({ directory: 'core' })).toEqual(['api/a.py', 'core/alone.py', 'core/c.py'])
  })
  it('limita grafos enormes e informa o total', () => {
    const modules = Array.from({ length: MAX_NODES + 30 }, (_, i) => file(`m/${i}.py`))
    const graph = buildGraph({ modules, edges: [edge('m/249.py', 'm/0.py')], cycles: [] }, base)
    expect(graph.nodes).toHaveLength(MAX_NODES)
    expect(graph.total).toBe(MAX_NODES + 30)
    expect(graph.nodes.map((n) => n.id)).toContain('m/249.py')
  })
  it('posiciona todos os nós, inclusive os isolados', () => {
    const graph = buildGraph(data, base)
    expect(layoutGraph(graph).size).toBe(graph.nodes.length)
  })
})
