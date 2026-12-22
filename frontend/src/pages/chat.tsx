import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowUp, FileCode2, Loader2, Plus, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { Markdown } from '@/components/markdown'
import { CodeBlock } from '@/components/misc'
import { ErrorState, Skeleton } from '@/components/states'
import { Button } from '@/components/ui/button'
import { FormError } from '@/components/ui/form'
import { useRepositoryContext } from '@/layouts/repository-layout'
import { api } from '@/lib/api'
import { useSettings } from '@/lib/queries'
import type { Citation, Message } from '@/lib/types'
import { cn } from '@/lib/utils'

const SUGGESTIONS = [
  'Como a autenticação funciona?',
  'Onde ficam os endpoints principais?',
  'Quais são os maiores problemas arquiteturais?',
  'Como os erros são tratados?',
]

function CitationItem({ citation, open }: { citation: Citation; open: boolean }) {
  return (
    <details open={open} className="group rounded-lg border bg-surface">
      <summary className="flex cursor-pointer items-center gap-2.5 px-3 py-2 text-[13px]">
        <span className="font-mono text-xs text-violet-ink">{citation.id}</span>
        <FileCode2 className="size-3.5 shrink-0 text-faint" />
        <span className="truncate font-mono text-[12.5px]">{citation.label}</span>
        {citation.symbol && <span className="truncate text-faint max-sm:hidden">{citation.symbol}</span>}
      </summary>
      <div className="p-2 pt-0">
        <CodeBlock code={citation.content} start={citation.kind === 'code' ? citation.start_line : null} />
      </div>
    </details>
  )
}

function MessageItem({ message }: { message: Message }) {
  if (message.role === 'user')
    return (
      <li className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-raised px-4 py-2.5 text-[15px] whitespace-pre-wrap">
        {message.content}
      </li>
    )
  return (
    <li className="animate-appear space-y-3">
      {message.kind === 'insufficient' && (
        <p className="text-[13px] font-medium text-medium">Evidência insuficiente no repositório</p>
      )}
      <Markdown>{message.content}</Markdown>
      {message.citations.length > 0 && (
        <div className="space-y-1.5">
          <p className="text-[13px] text-faint">
            {message.kind === 'retrieval' ? 'Trechos encontrados' : 'Fontes'}
          </p>
          {message.citations.map((c) => (
            <CitationItem key={c.id} citation={c} open={message.kind === 'retrieval' && c.kind !== 'code'} />
          ))}
        </div>
      )}
      {message.model && <p className="text-xs text-faint">Escrito por {message.model.split('/').pop()}</p>}
    </li>
  )
}

export default function ChatPage() {
  const { repository } = useRepositoryContext()
  const [params, setParams] = useSearchParams()
  const current = params.get('conversa')
  const client = useQueryClient()
  const settings = useSettings()
  const [draft, setDraft] = useState('')
  const end = useRef<HTMLDivElement>(null)
  const listKey = ['conversations', repository.id]
  const list = useQuery({ queryKey: listKey, queryFn: () => api.conversations(repository.id) })
  const conversation = useQuery({
    queryKey: ['conversation', current],
    queryFn: () => api.conversation(current!),
    enabled: !!current,
  })

  const ask = useMutation({
    mutationFn: async (question: string) => {
      const id = current ?? (await api.createConversation(repository.id, question.slice(0, 80))).id
      try {
        await api.ask(id, question)
      } catch (error) {
        // Não deixa para trás uma conversa vazia quando a primeira pergunta falha.
        if (!current) await api.deleteConversation(id).catch(() => undefined)
        throw error
      }
      return id
    },
    onSuccess: async (id) => {
      setDraft('')
      await client.invalidateQueries({ queryKey: ['conversation', id] })
      if (!current) setParams({ conversa: id }, { replace: true })
      void client.invalidateQueries({ queryKey: listKey })
    },
  })
  const remove = useMutation({
    mutationFn: api.deleteConversation,
    onSuccess: (_, id) => {
      if (id === current) setParams({}, { replace: true })
      void client.invalidateQueries({ queryKey: listKey })
    },
  })
  const messages = current ? (conversation.data?.messages ?? []) : []
  useEffect(() => {
    if (messages.length || ask.isPending) end.current?.scrollIntoView({ block: 'end' })
  }, [messages.length, ask.isPending])
  const send = (text: string) => {
    if (text.trim() && !ask.isPending) ask.mutate(text.trim())
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[230px_minmax(0,1fr)]">
      <aside aria-label="Conversas" className="space-y-2">
        <Button
          variant="outline"
          className="w-full"
          onClick={() => {
            setParams({})
            ask.reset()
          }}
        >
          <Plus /> Nova conversa
        </Button>
        <ul className="max-h-40 overflow-y-auto lg:max-h-[60vh]">
          {list.data?.map((c) => (
            <li
              key={c.id}
              className={cn(
                'group flex items-center rounded-lg',
                c.id === current ? 'bg-raised' : 'hover:bg-raised/60',
              )}
            >
              <button
                type="button"
                className="min-w-0 flex-1 truncate px-3 py-2 text-left text-sm"
                title={c.title}
                onClick={() => {
                  setParams({ conversa: c.id })
                  ask.reset()
                }}
              >
                {c.title}
              </button>
              <Button
                variant="ghost"
                size="icon"
                className="size-8 opacity-60 hover:opacity-100"
                aria-label={`Apagar conversa ${c.title}`}
                disabled={remove.isPending}
                onClick={() => remove.mutate(c.id)}
              >
                <Trash2 />
              </Button>
            </li>
          ))}
        </ul>
        {remove.isError && <FormError>{remove.error.message}</FormError>}
      </aside>
      <section className="flex min-h-[62vh] min-w-0 flex-col">
        <div className="flex-1">
          {current && conversation.isPending ? (
            <Skeleton className="h-48" />
          ) : current && conversation.isError ? (
            <ErrorState error={conversation.error} onRetry={() => conversation.refetch()} />
          ) : (
            <>
              {!messages.length && !ask.isPending && (
                <div className="max-w-xl py-6">
                  <h2 className="text-xl font-semibold">Pergunte sobre {repository.name}</h2>
                  <p className="mt-2 text-[15px] leading-relaxed text-soft">
                    As respostas citam os arquivos em que se baseiam. Quando o código não sustenta uma
                    resposta, o chat diz isso.
                  </p>
                  <ul className="mt-6 flex flex-wrap gap-2">
                    {SUGGESTIONS.map((s) => (
                      <li key={s}>
                        <Button variant="outline" size="sm" className="font-normal" onClick={() => send(s)}>
                          {s}
                        </Button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <ul className="max-w-3xl space-y-7" aria-live="polite">
                {messages.map((m) => (
                  <MessageItem key={m.id} message={m} />
                ))}
                {ask.isPending && (
                  <>
                    <li className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-raised px-4 py-2.5 text-[15px] whitespace-pre-wrap">
                      {ask.variables}
                    </li>
                    <li role="status" className="flex items-center gap-2.5 text-sm text-soft">
                      <Loader2 className="size-4 animate-spin" /> Buscando no código
                    </li>
                  </>
                )}
              </ul>
            </>
          )}
          <div ref={end} className="h-28" />
        </div>
        <form
          className="sticky bottom-0 max-w-3xl space-y-2 bg-bg pb-4"
          onSubmit={(e) => {
            e.preventDefault()
            send(draft)
          }}
        >
          {ask.isError && <FormError>{ask.error.message}</FormError>}
          <div className="flex items-end gap-2 rounded-2xl border border-line-strong bg-surface p-2 focus-within:border-violet">
            <textarea
              aria-label="Sua pergunta"
              placeholder="Pergunte sobre o código"
              rows={1}
              maxLength={2000}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault()
                  send(draft)
                }
              }}
              className="field-sizing-content max-h-40 min-h-9 flex-1 resize-none bg-transparent px-2 py-1.5 text-[15px] placeholder:text-faint focus-visible:outline-none"
            />
            <Button
              type="submit"
              size="icon"
              aria-label="Enviar pergunta"
              disabled={!draft.trim() || ask.isPending}
            >
              <ArrowUp />
            </Button>
          </div>
          {settings.data && !settings.data.ai_available && (
            <p className="text-[13px] text-faint">
              Sem provedor de IA, o chat mostra os trechos mais relevantes, sem redigir uma resposta.{' '}
              <Link to="/configuracoes" className="text-violet-ink underline">
                Configurar
              </Link>
            </p>
          )}
        </form>
      </section>
    </div>
  )
}
