import '@xyflow/react/dist/base.css'
import { useQuery } from '@tanstack/react-query'
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import { RefreshCcwDot, Search, X } from 'lucide-react'
import { memo, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { SeverityMark } from '@/components/severity'
import { barColor } from '@/components/spectrum'
import { EmptyState, ErrorState, Skeleton } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/form'
import { useRepositoryContext } from '@/layouts/repository-layout'
import { api } from '@/lib/api'
import { number, percent, plural } from '@/lib/format'
import {
  buildGraph,
  layoutGraph,
  NODE_HEIGHT,
  NODE_WIDTH,
  type Graph,
  type GraphFilters,
  type GraphNode,
  type Level,
} from '@/lib/graph'
import type { Architecture } from '@/lib/types'
import { cn } from '@/lib/utils'

const nodeColor = (n: GraphNode) =>
  barColor({ path: n.id, sloc: n.sloc, issue_count: n.issues, worst_severity: n.worst, max_complexity: 0 })

type ModuleNode = Node<{ item: GraphNode; dim: boolean; focus: boolean }, 'module'>

const Module = memo(function Module({ data }: NodeProps<ModuleNode>) {
  const { item, dim, focus } = data
  return (
    <div
      className={cn(
        'flex items-stretch gap-2.5 overflow-hidden rounded-lg border bg-surface pr-3 transition-opacity',
        focus ? 'border-violet ring-2 ring-violet/40' : 'border-line-strong',
        dim && 'opacity-20',
      )}
      style={{ width: NODE_WIDTH, height: NODE_HEIGHT }}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!size-1 !min-w-0 !border-0 !bg-line-strong"
        isConnectable={false}
      />
      <span className="w-1.5 shrink-0" style={{ background: nodeColor(item) }} />
      <span className="flex min-w-0 flex-1 flex-col justify-center">
        <span className="flex items-center gap-1.5 text-[13px] font-medium">
          <span className="truncate" title={item.id}>
            {item.label}
          </span>
          {item.inCycle && (
            <RefreshCcwDot className="size-3.5 shrink-0 text-high" aria-label="Participa de um ciclo" />
          )}
        </span>
        <span className="truncate text-[11px] text-faint">
          {item.parent ? `${item.parent} · ` : `${plural(item.files.length, 'arquivo', 'arquivos')} · `}
          {plural(item.sloc, 'linha', 'linhas')}
        </span>
      </span>
      <Handle
        type="source"
        position={Position.Right}
        className="!size-1 !min-w-0 !border-0 !bg-line-strong"
        isConnectable={false}
      />
    </div>
  )
})
const nodeTypes = { module: Module }
const MIN_READABLE_ZOOM = 0.45

function Canvas({
  graph,
  selected,
  matches,
  onSelect,
}: {
  graph: Graph
  selected: string | null
  matches: Set<string> | null
  onSelect: (id: string | null) => void
}) {
  const flow = useReactFlow()
  const positions = useMemo(() => layoutGraph(graph), [graph])
  const near = useMemo(() => {
    if (!selected) return matches
    const set = new Set([selected])
    for (const e of graph.edges)
      if (e.source === selected || e.target === selected) set.add(e.source).add(e.target)
    return set
  }, [graph, selected, matches])

  const nodes: ModuleNode[] = graph.nodes.map((item) => ({
    id: item.id,
    type: 'module',
    position: positions.get(item.id)!,
    data: {
      item,
      dim: near !== null && !near.has(item.id),
      focus: item.id === selected || (!selected && !!matches?.has(item.id)),
    },
    width: NODE_WIDTH,
    height: NODE_HEIGHT,
    ariaLabel: `${item.id}, ${plural(item.issues, 'achado', 'achados')}`,
  }))
  const edges: Edge[] = graph.edges.map((e) => {
    const touches = e.source === selected || e.target === selected
    const color = e.inCycle ? 'var(--high)' : touches ? 'var(--violet)' : 'var(--line-strong)'
    return {
      id: e.id,
      source: e.source,
      target: e.target,
      focusable: false,
      style: {
        stroke: color,
        strokeWidth: touches ? 2 : 1.2,
        opacity: near && !touches ? 0.12 : 1,
        strokeDasharray: e.imports.every((i) => i.type_only) ? '4 4' : undefined,
      },
      markerEnd: { type: MarkerType.ArrowClosed, color, width: 14, height: 14 },
    }
  })
  useEffect(() => {
    const places = [...positions.values()]
    if (!places.length) return
    const x = Math.min(...places.map((p) => p.x))
    const y = Math.min(...places.map((p) => p.y))
    const width = Math.max(...places.map((p) => p.x)) + NODE_WIDTH - x
    const height = Math.max(...places.map((p) => p.y)) + NODE_HEIGHT - y
    // Espera o React Flow medir o contêiner.
    const timer = setTimeout(async () => {
      await flow.fitBounds({ x, y, width, height }, { padding: 0.08 })
      if (flow.getZoom() >= MIN_READABLE_ZOOM) return
      // Grafo grande demais para caber legível: começa pelo módulo mais conectado, e o minimapa dá o contexto.
      const degree = new Map<string, number>()
      for (const e of graph.edges)
        for (const id of [e.source, e.target]) degree.set(id, (degree.get(id) ?? 0) + 1)
      const [hub] = [...degree].sort((a, b) => b[1] - a[1])
      const at = hub && positions.get(hub[0])
      if (at) void flow.setCenter(at.x + NODE_WIDTH / 2, at.y + NODE_HEIGHT / 2, { zoom: MIN_READABLE_ZOOM })
    }, 60)
    return () => clearTimeout(timer)
  }, [graph, positions, flow])
  // O item escolhido na busca ou no painel lateral pode estar fora da área visível.
  useEffect(() => {
    const at = selected && positions.get(selected)
    if (at)
      void flow.setCenter(at.x + NODE_WIDTH / 2, at.y + NODE_HEIGHT / 2, {
        zoom: Math.max(flow.getZoom(), 0.8),
        duration: 350,
      })
  }, [selected, positions, flow])

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      nodeTypes={nodeTypes}
      nodesDraggable={false}
      nodesConnectable={false}
      deleteKeyCode={null}
      minZoom={0.08}
      onNodeClick={(_, node) => onSelect(node.id)}
      onPaneClick={() => onSelect(null)}
      onKeyDown={(event) => {
        const id = (event.target as HTMLElement).closest('.react-flow__node')?.getAttribute('data-id')
        if (id && (event.key === 'Enter' || event.key === ' ')) onSelect(id)
        if (event.key === 'Escape') onSelect(null)
      }}
    >
      <Background gap={24} color="var(--line)" />
      <Controls showInteractive={false} />
      <MiniMap
        className="max-md:hidden"
        pannable
        zoomable
        nodeColor={(n) => nodeColor((n as ModuleNode).data.item)}
        maskColor="color-mix(in srgb, var(--bg) 70%, transparent)"
      />
    </ReactFlow>
  )
}

function Connections({
  title,
  items,
  onSelect,
}: {
  title: string
  items: { id: string; note: string }[]
  onSelect: (id: string) => void
}) {
  return (
    <div>
      <h3 className="text-sm font-medium">
        {title} <span className="font-mono text-xs text-faint">{items.length}</span>
      </h3>
      {items.length === 0 ? (
        <p className="mt-1 text-[13px] text-faint">Nenhum arquivo visível.</p>
      ) : (
        <ul className="mt-1.5 max-h-44 overflow-y-auto">
          {items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => onSelect(item.id)}
                className="-mx-2 w-full rounded-md px-2 py-1 text-left hover:bg-raised"
              >
                <span className="block truncate font-mono text-[12.5px]" title={item.id}>
                  {item.id}
                </span>
                <span className="block truncate text-xs text-faint" title={item.note}>
                  {item.note}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Inspector({
  node,
  graph,
  data,
  onSelect,
  onOpen,
}: {
  node: GraphNode
  graph: Graph
  data: Architecture
  onSelect: (id: string | null) => void
  onOpen: (directory: string) => void
}) {
  const file = node.parent ? (node.files[0] ?? null) : null
  const describe = ([first, ...others]: Graph['edges'][number]['imports']) =>
    file && first && !others.length
      ? `linha ${first.line}: ${first.statement}`
      : plural(others.length + 1, 'importação', 'importações')
  const cycle = file && data.cycles.find((c) => c.includes(file.path))
  return (
    <div className="animate-appear space-y-5">
      <div className="flex items-start gap-2">
        <h2 className="min-w-0 flex-1 font-mono text-sm leading-snug font-medium break-all">{node.id}</h2>
        <Button
          variant="ghost"
          size="icon"
          className="-mt-1.5 -mr-1.5 size-8"
          aria-label="Fechar detalhes"
          onClick={() => onSelect(null)}
        >
          <X />
        </Button>
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm [&_dd]:font-medium [&_dt]:text-[13px] [&_dt]:text-faint">
        <div>
          <dt>Linhas de código</dt>
          <dd>{number(node.sloc)}</dd>
        </div>
        <div>
          <dt>Achados</dt>
          <dd className="flex items-center gap-2">
            {node.issues} {node.worst && <SeverityMark severity={node.worst} compact />}
          </dd>
        </div>
        {file ? (
          <>
            <div>
              <dt>Funções</dt>
              <dd>{file.function_count}</dd>
            </div>
            <div>
              <dt>Complexidade máxima</dt>
              <dd>{number(file.max_complexity)}</dd>
            </div>
            <div>
              <dt>Usado por / usa</dt>
              <dd>
                {file.fan_in} / {file.fan_out}
              </dd>
            </div>
            <div>
              <dt title="Quanto o arquivo depende dos outros em relação a quanto dependem dele">
                Instabilidade
              </dt>
              <dd>{percent(file.instability)}</dd>
            </div>
          </>
        ) : (
          <div>
            <dt>Arquivos</dt>
            <dd>{node.files.length}</dd>
          </div>
        )}
      </dl>
      {file?.is_hub && (
        <p className="text-[13px] leading-relaxed text-soft">
          Muitos arquivos dependem deste e ele depende de muitos: mudanças aqui tendem a se espalhar.
        </p>
      )}
      {cycle && (
        <p className="rounded-lg border border-high/40 px-3 py-2 text-[13px] leading-relaxed">
          Dependência circular:{' '}
          <span className="font-mono text-xs break-all">{[...cycle, cycle[0]].join(' → ')}</span>
        </p>
      )}
      {file ? (
        <Button asChild variant="outline" size="sm">
          <Link to={`../achados?path=${encodeURIComponent(file.path)}`}>Ver achados do arquivo</Link>
        </Button>
      ) : (
        <Button variant="outline" size="sm" onClick={() => onOpen(node.id)}>
          Abrir arquivos do diretório
        </Button>
      )}
      <Connections
        title="Importa"
        onSelect={onSelect}
        items={graph.edges
          .filter((e) => e.source === node.id)
          .map((e) => ({ id: e.target, note: describe(e.imports) }))}
      />
      <Connections
        title="Importado por"
        onSelect={onSelect}
        items={graph.edges
          .filter((e) => e.target === node.id)
          .map((e) => ({ id: e.source, note: describe(e.imports) }))}
      />
    </div>
  )
}

function Explorer({ data }: { data: Architecture }) {
  const [filters, setFilters] = useState<GraphFilters>(() => ({
    level: data.modules.filter((m) => !m.is_test).length > 60 ? 'directory' : 'file',
    directory: null,
    onlyCycles: false,
    hideTests: true,
    hideTypeOnly: false,
    hideIsolated: true,
  }))
  const [selected, setSelected] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const graph = useMemo(() => buildGraph(data, filters), [data, filters])
  const update = (change: Partial<GraphFilters>) => {
    setFilters({ ...filters, ...change })
    setSelected(null)
  }
  const matches = useMemo(() => {
    const term = search.trim().toLowerCase()
    return term
      ? new Set(graph.nodes.filter((n) => n.id.toLowerCase().includes(term)).map((n) => n.id))
      : null
  }, [graph, search])
  const node = graph.nodes.find((n) => n.id === selected)

  const toggle = (name: 'onlyCycles' | 'hideTests' | 'hideTypeOnly' | 'hideIsolated', label: string) => (
    <label className="flex cursor-pointer items-center gap-2 text-sm whitespace-nowrap">
      <input
        type="checkbox"
        className="size-4 accent-[var(--violet-fill)]"
        checked={filters[name]}
        onChange={(e) => update({ [name]: e.target.checked })}
      />
      {label}
    </label>
  )
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
        <div
          role="group"
          aria-label="Nível de detalhe"
          className="flex rounded-lg border border-line-strong p-0.5"
        >
          {(
            [
              ['directory', 'Diretórios'],
              ['file', 'Arquivos'],
            ] as [Level, string][]
          ).map(([level, label]) => (
            <button
              key={level}
              type="button"
              aria-pressed={filters.level === level}
              onClick={() => update({ level, directory: null })}
              className={cn(
                'rounded-md px-3 py-1.5 text-sm',
                filters.level === level ? 'bg-raised font-medium' : 'text-soft hover:text-ink',
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="relative w-full sm:w-60">
          <Search className="pointer-events-none absolute top-3 left-3 size-4 text-faint" />
          <Input
            type="search"
            aria-label="Buscar no grafo"
            placeholder="Buscar arquivo ou pasta"
            className="pl-9"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setSelected(null)
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && matches?.size) setSelected([...matches][0] ?? null)
            }}
          />
        </div>
        {toggle('onlyCycles', 'Só ciclos')}
        {toggle('hideTests', 'Ocultar testes')}
        {toggle('hideTypeOnly', 'Ocultar imports de tipo')}
        {toggle('hideIsolated', 'Ocultar isolados')}
      </div>
      {filters.directory !== null && (
        <p className="flex items-center gap-2 text-sm text-soft">
          Arquivos de <span className="font-mono text-[13px] text-ink">{filters.directory}</span> e seus
          vizinhos diretos
          <Button variant="ghost" size="sm" onClick={() => update({ directory: null })}>
            <X /> Ver todos
          </Button>
        </p>
      )}
      <div className="grid overflow-hidden rounded-2xl border bg-surface lg:grid-cols-[minmax(0,1fr)_310px]">
        <div className="h-[62vh] min-h-96 lg:h-[72vh]">
          {graph.nodes.length ? (
            <ReactFlowProvider>
              <Canvas
                graph={graph}
                selected={node ? selected : null}
                matches={matches}
                onSelect={setSelected}
              />
            </ReactFlowProvider>
          ) : (
            <div className="grid h-full place-items-center p-8 text-center text-sm text-soft">
              {filters.onlyCycles
                ? 'Nenhuma dependência circular com estes filtros.'
                : 'Nenhum módulo ligado a outro com estes filtros. Desmarque "Ocultar isolados" para ver todos.'}
            </div>
          )}
        </div>
        <aside
          className="max-h-[72vh] overflow-y-auto border-t p-5 lg:border-t-0 lg:border-l"
          aria-label="Detalhes"
          aria-live="polite"
        >
          {node ? (
            <Inspector
              node={node}
              graph={graph}
              data={data}
              onSelect={setSelected}
              onOpen={(directory) => update({ level: 'file', directory })}
            />
          ) : (
            <div className="space-y-5 text-sm">
              <p className="text-soft">
                {matches
                  ? plural(matches.size, 'resultado', 'resultados')
                  : `${plural(graph.nodes.length, filters.level === 'file' ? 'arquivo' : 'diretório', filters.level === 'file' ? 'arquivos' : 'diretórios')} e ${plural(graph.edges.length, 'ligação', 'ligações')}`}
                {graph.total > graph.nodes.length && `. Exibindo os mais conectados de ${graph.total}`}.
                Selecione um item para ver o que ele importa e quem depende dele.
              </p>
              <ul className="space-y-2 text-[13px] text-soft">
                <li className="flex items-center gap-2.5">
                  <span className="h-px w-6 bg-line-strong" /> importa, no sentido da seta
                </li>
                <li className="flex items-center gap-2.5">
                  <span className="h-0 w-6 border-t border-dashed border-line-strong" /> só tipos
                </li>
                <li className="flex items-center gap-2.5">
                  <span className="h-0.5 w-6 bg-high" /> parte de um ciclo
                </li>
                <li>A faixa colorida indica o achado mais grave, como no espectro.</li>
              </ul>
              <div>
                <h2 className="font-medium">
                  Ciclos <span className="font-mono text-xs text-faint">{data.cycles.length}</span>
                </h2>
                {data.cycles.length === 0 ? (
                  <p className="mt-1 text-[13px] text-faint">Nenhuma dependência circular encontrada.</p>
                ) : (
                  <ul className="mt-2 space-y-2">
                    {data.cycles.slice(0, 10).map((cycle) => (
                      <li
                        key={cycle.join()}
                        className="font-mono text-xs leading-relaxed break-all text-soft"
                      >
                        {[...cycle, cycle[0]].join(' → ')}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}

export default function ArchitecturePage() {
  const { analysis } = useRepositoryContext()
  const query = useQuery({
    queryKey: ['architecture', analysis.id],
    queryFn: () => api.architecture(analysis.id),
    staleTime: Infinity,
  })
  if (query.isPending) return <Skeleton className="h-[70vh]" />
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />
  if (!query.data.modules.length)
    return (
      <EmptyState title="Sem módulos para mapear">
        O grafo é montado a partir de imports em Python, JavaScript e TypeScript.
      </EmptyState>
    )
  return <Explorer key={analysis.id} data={query.data} />
}
