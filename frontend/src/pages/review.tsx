import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Loader2, Sparkles } from 'lucide-react'
import { Link } from 'react-router'
import { IssueCard } from '@/components/issue-card'
import { Markdown } from '@/components/markdown'
import { CodeBlock } from '@/components/misc'
import { EmptyState, ErrorState, PageSkeleton } from '@/components/states'
import { Button } from '@/components/ui/button'
import { FormError } from '@/components/ui/form'
import { useRepositoryContext } from '@/layouts/repository-layout'
import { api } from '@/lib/api'
import { CONFIDENCE_LABEL, dateTime, plural } from '@/lib/format'
import type { Recommendation } from '@/lib/types'

function RecommendationItem({ item }: { item: Recommendation }) {
  return (
    <li className="grid gap-x-8 gap-y-4 border-t py-7 first:border-0 first:pt-0 lg:grid-cols-2">
      <div className="min-w-0 space-y-3">
        <h3 className="text-base font-semibold">
          {item.priority}. {item.title}
        </h3>
        <Markdown>{item.explanation}</Markdown>
        {item.consequence && (
          <p className="text-[15px] leading-relaxed">
            <strong className="font-medium">Se nada mudar:</strong> {item.consequence}
          </p>
        )}
        <div className="text-[15px] leading-relaxed">
          <strong className="font-medium">Sugestão:</strong> {item.recommendation}
        </div>
        {item.example && (
          <div>
            <p className="mb-1.5 text-[13px] text-faint">Exemplo escrito pela IA, não testado</p>
            <CodeBlock code={item.example} />
          </div>
        )}
        <p className="text-[13px] text-faint">Confiança da IA: {CONFIDENCE_LABEL[item.confidence]}</p>
      </div>
      <div className="min-w-0">
        <p className="mb-2 text-[13px] text-faint">Evidência, detectada por {item.issue.tool}</p>
        <ul className="overflow-hidden rounded-xl border bg-surface">
          <IssueCard issue={item.issue} initiallyOpen />
        </ul>
        {item.related_issue_ids.length > 0 && (
          <p className="mt-2 text-[13px] text-faint">
            Relaciona mais {plural(item.related_issue_ids.length, 'achado', 'achados')}.
          </p>
        )}
      </div>
    </li>
  )
}

export default function ReviewPage() {
  const { analysis } = useRepositoryContext()
  const client = useQueryClient()
  const key = ['review', analysis.id]
  const query = useQuery({
    queryKey: key,
    queryFn: () => api.review(analysis.id),
    refetchInterval: (q) =>
      ['queued', 'running'].includes(q.state.data?.review?.status ?? '') ? 2000 : false,
  })
  const start = useMutation({
    mutationFn: () => api.startReview(analysis.id),
    onSettled: () => client.invalidateQueries({ queryKey: key }),
  })
  if (query.isPending) return <PageSkeleton />
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />
  const { ai_available: available, review } = query.data
  const running = review?.status === 'queued' || review?.status === 'running'
  const run = (label: string, variant: 'primary' | 'outline' = 'primary') => (
    <Button variant={variant} onClick={() => start.mutate()} disabled={start.isPending || running}>
      <Sparkles /> {label}
    </Button>
  )

  if (!available && !review)
    return (
      <EmptyState
        title="Configure um provedor de IA para usar a revisão"
        action={
          <Button asChild>
            <Link to="/configuracoes">Abrir configurações</Link>
          </Button>
        }
      >
        A revisão prioriza e explica os achados que as ferramentas já encontraram. Sem uma chave de IA, os{' '}
        <Link to="../achados" className="text-violet-ink underline">
          achados
        </Link>{' '}
        e a nota continuam completos: nenhum dos dois depende de IA.
      </EmptyState>
    )
  return (
    <div className="space-y-6">
      {start.isError && <FormError>{start.error.message}</FormError>}
      {!review && (
        <EmptyState title="Peça uma revisão desta análise" action={run('Gerar revisão')}>
          Os achados mais relevantes e os trechos de código ligados a eles são enviados ao provedor
          configurado, com segredos mascarados. Arquivos e linhas vêm sempre da análise, nunca do modelo.
        </EmptyState>
      )}
      {running && (
        <p
          role="status"
          className="flex items-center gap-3 rounded-2xl border border-violet/40 bg-surface p-5 text-sm"
        >
          <Loader2 className="size-4 animate-spin text-violet-ink" /> O modelo {review.model} está lendo{' '}
          {plural(review.issues_sent, 'achado', 'achados')}. Você pode sair desta página.
        </p>
      )}
      {review?.status === 'failed' && (
        <div role="alert" className="space-y-3 rounded-2xl border border-critical/40 bg-surface p-5">
          <p className="text-sm">
            <strong className="font-medium">A revisão falhou.</strong> {review.error}
          </p>
          {available && run('Tentar de novo', 'outline')}
        </div>
      )}
      {review?.status === 'completed' && (
        <>
          <section className="rounded-2xl border bg-surface p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <h2 className="text-lg font-semibold">Resumo da revisão</h2>
              {available && run('Gerar outra', 'outline')}
            </div>
            <div className="mt-3 max-w-prose">
              <Markdown>{review.summary}</Markdown>
            </div>
            <p className="mt-5 text-[13px] text-faint">
              Escrito por {review.model} em {dateTime(review.created_at)}, a partir de{' '}
              {plural(review.issues_sent, 'achado', 'achados')} das ferramentas.
              {review.discarded > 0 &&
                ` ${plural(review.discarded, 'item descartado', 'itens descartados')} por citar algo que não existe na análise.`}{' '}
              Confira antes de aplicar.
            </p>
          </section>
          <ol>
            {review.recommendations.map((r) => (
              <RecommendationItem key={r.id} item={r} />
            ))}
          </ol>
        </>
      )}
    </div>
  )
}
