import dagre from '@dagrejs/dagre'
import type { Architecture, DependencyEdge, FileInfo, Severity } from './types'
import { SEVERITIES } from './format'

export type Level = 'directory' | 'file'
export interface GraphFilters {
  level: Level
  directory: string | null
  onlyCycles: boolean
  hideTests: boolean
  hideTypeOnly: boolean
  hideIsolated: boolean
}
export interface GraphNode {
  id: string
  label: string
  parent: string
  files: FileInfo[]
  sloc: number
  issues: number
  worst: Severity | null
  inCycle: boolean
  isHub: boolean
}
export interface GraphEdge {
  id: string
  source: string
  target: string
  imports: DependencyEdge[]
  inCycle: boolean
}
export interface Graph {
  nodes: GraphNode[]
  edges: GraphEdge[]
  /** Quantos nós existiam antes do corte por tamanho. */
  total: number
}

export const MAX_NODES = 220
export const NODE_WIDTH = 210
export const NODE_HEIGHT = 58

export const directoryOf = (path: string) =>
  path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : '(raiz)'

const worst = (a: Severity | null, b: Severity | null) =>
  !a ? b : !b ? a : SEVERITIES.indexOf(a) <= SEVERITIES.indexOf(b) ? a : b

export function buildGraph(data: Architecture, filters: GraphFilters): Graph {
  const group = new Map<string, number>()
  data.cycles.forEach((cycle, index) => cycle.forEach((path) => group.set(path, index)))
  const cyclic = (edge: DependencyEdge) =>
    group.has(edge.source) && group.get(edge.source) === group.get(edge.target)

  const modules = new Map(
    data.modules
      .filter((m) => !(filters.hideTests && m.is_test) && !(filters.onlyCycles && !group.has(m.path)))
      .map((m) => [m.path, m]),
  )
  const imports = data.edges.filter(
    (e) =>
      modules.has(e.source) &&
      modules.has(e.target) &&
      !(filters.hideTypeOnly && e.type_only) &&
      !(filters.onlyCycles && !cyclic(e)),
  )
  const byFile = filters.level === 'file'
  const idOf = (path: string) => (byFile ? path : directoryOf(path))

  const nodes = new Map<string, GraphNode>()
  for (const module of modules.values()) {
    const id = idOf(module.path)
    const node = nodes.get(id) ?? {
      id,
      label: byFile ? module.path.slice(module.path.lastIndexOf('/') + 1) : id,
      parent: byFile ? directoryOf(module.path) : '',
      files: [],
      sloc: 0,
      issues: 0,
      worst: null,
      inCycle: false,
      isHub: false,
    }
    node.files.push(module)
    node.sloc += module.sloc
    node.issues += module.issue_count
    node.worst = worst(node.worst, module.worst_severity)
    node.inCycle ||= module.in_cycle
    node.isHub ||= byFile && module.is_hub
    nodes.set(id, node)
  }
  const edges = new Map<string, GraphEdge>()
  for (const item of imports) {
    const source = idOf(item.source)
    const target = idOf(item.target)
    if (source === target) continue
    const id = `${source}→${target}`
    const edge = edges.get(id) ?? { id, source, target, imports: [], inCycle: false }
    edge.imports.push(item)
    edge.inCycle ||= cyclic(item)
    edges.set(id, edge)
  }

  // Dentro de um diretório, os vizinhos diretos continuam visíveis para dar contexto.
  if (byFile && filters.directory !== null) {
    const inside = new Set([...nodes.keys()].filter((id) => directoryOf(id) === filters.directory))
    const keep = new Set(inside)
    for (const [id, edge] of edges) {
      if (inside.has(edge.source) || inside.has(edge.target)) keep.add(edge.source).add(edge.target)
      else edges.delete(id)
    }
    for (const id of nodes.keys()) if (!keep.has(id)) nodes.delete(id)
  }

  const degree = new Map<string, number>()
  for (const edge of edges.values())
    for (const id of [edge.source, edge.target]) degree.set(id, (degree.get(id) ?? 0) + 1)
  let shown = [...nodes.values()].filter((n) => !filters.hideIsolated || degree.has(n.id))
  const total = shown.length
  if (total > MAX_NODES)
    shown = shown.sort((a, b) => (degree.get(b.id) ?? 0) - (degree.get(a.id) ?? 0)).slice(0, MAX_NODES)
  const ids = new Set(shown.map((n) => n.id))
  return {
    nodes: shown,
    edges: [...edges.values()].filter((e) => ids.has(e.source) && ids.has(e.target)),
    total,
  }
}

export function layoutGraph(graph: Graph) {
  const g = new dagre.graphlib.Graph()
  g.setGraph({ rankdir: 'LR', nodesep: 16, ranksep: 70, marginx: 20, marginy: 20 })
  g.setDefaultEdgeLabel(() => ({}))
  const linked = new Set(graph.edges.flatMap((e) => [e.source, e.target]))
  graph.nodes
    .filter((n) => linked.has(n.id))
    .forEach((n) => g.setNode(n.id, { width: NODE_WIDTH, height: NODE_HEIGHT }))
  // Imports de tipo e imports tardios não definem camadas: usá-los estica o grafo em uma fila longa.
  graph.edges
    .filter((e) => e.imports.some((i) => !i.type_only && !i.deferred))
    .forEach((e) => g.setEdge(e.source, e.target))
  dagre.layout(g)
  const positions = new Map<string, { x: number; y: number }>()
  let bottom = 0
  for (const id of g.nodes()) {
    const { x, y } = g.node(id)
    positions.set(id, { x: x - NODE_WIDTH / 2, y: y - NODE_HEIGHT / 2 })
    bottom = Math.max(bottom, y + NODE_HEIGHT)
  }
  // Nós sem ligação ficam em grade abaixo do grafo, em vez de uma coluna interminável.
  graph.nodes
    .filter((n) => !linked.has(n.id))
    .forEach((n, i) =>
      positions.set(n.id, {
        x: 20 + (i % 6) * (NODE_WIDTH + 20),
        y: bottom + 40 + Math.floor(i / 6) * (NODE_HEIGHT + 16),
      }),
    )
  return positions
}
