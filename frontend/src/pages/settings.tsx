import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Loader2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ErrorState, PageSkeleton, Panel } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Field, FormError, Input, Select } from '@/components/ui/form'
import { api } from '@/lib/api'
import { number } from '@/lib/format'
import { useMe, useMeta, useSettings } from '@/lib/queries'
import type { Settings } from '@/lib/types'

function SettingsForm({ saved }: { saved: Settings }) {
  const [form, setForm] = useState({
    ai_provider: saved.ai_provider,
    ai_model: saved.ai_model,
    ai_base_url: saved.ai_base_url,
    embedding_provider: saved.embedding_provider,
    embedding_model: saved.embedding_model,
    hide_info: saved.hide_info,
  })
  const [key, setKey] = useState('')
  const client = useQueryClient()
  const test = useMutation({ mutationFn: api.testAi })
  const save = useMutation({
    mutationFn: (extra: { ai_api_key?: string }) =>
      api.saveSettings({ ...form, ...(key ? { ai_api_key: key } : {}), ...extra }),
    onSuccess: (data) => {
      client.setQueryData(['settings'], data)
      void client.invalidateQueries({ queryKey: ['review'] })
      setKey('')
      test.reset()
    },
  })
  const set = <K extends keyof typeof form>(name: K, value: (typeof form)[K]) => {
    setForm({ ...form, [name]: value })
    save.reset()
  }
  const compatible = form.ai_provider === 'openai_compatible'
  const own = compatible || form.ai_provider === 'anthropic'
  const needsUrl = compatible || form.embedding_provider === 'openai_compatible'
  const moved =
    saved.has_api_key && (form.ai_provider !== saved.ai_provider || form.ai_base_url !== saved.ai_base_url)
  const installed = saved.installation_provider === 'none' ? 'nenhum provedor' : saved.installation_provider
  return (
    <form
      className="space-y-6"
      onSubmit={(e: FormEvent) => {
        e.preventDefault()
        save.mutate({})
      }}
    >
      <Panel
        title="Provedor de IA"
        aside={saved.ai_available ? `em uso: ${saved.active_model}` : 'desativado'}
      >
        <div className="space-y-4">
          <Field label="Provedor" hint="Usado na revisão e no chat. A nota e os achados não dependem de IA.">
            <Select
              value={form.ai_provider}
              onChange={(e) => set('ai_provider', e.target.value as Settings['ai_provider'])}
            >
              <option value="default">Padrão da instalação ({installed})</option>
              <option value="anthropic">Anthropic</option>
              <option value="openai_compatible">Compatível com a API da OpenAI</option>
              <option value="none">Não usar IA</option>
            </Select>
          </Field>
          {own && (
            <Field
              label="Modelo"
              hint={
                compatible
                  ? 'Precisa aceitar saída estruturada em JSON Schema.'
                  : 'Em branco, usa claude-opus-5-6, que exige retenção de dados de 30 dias na conta da Anthropic.'
              }
            >
              <Input
                value={form.ai_model}
                onChange={(e) => set('ai_model', e.target.value)}
                required={compatible}
                maxLength={120}
              />
            </Field>
          )}
          {needsUrl && (
            <Field label="Endereço da API" hint="Exemplo: https://api.exemplo.com/v1">
              <Input
                type="url"
                value={form.ai_base_url}
                onChange={(e) => set('ai_base_url', e.target.value)}
                required
                maxLength={300}
              />
            </Field>
          )}
          {(own || needsUrl) && (
            <Field
              label="Chave de API"
              hint={
                moved && !key
                  ? 'O destino mudou: ao salvar, a chave atual será descartada. Informe a do novo provedor.'
                  : saved.has_api_key
                    ? 'Há uma chave salva. Preencha só para trocar.'
                    : 'Fica cifrada no servidor e nunca volta para o navegador.'
              }
            >
              <Input
                type="password"
                autoComplete="off"
                value={key}
                onChange={(e) => setKey(e.target.value)}
                placeholder={saved.has_api_key ? '••••••••' : ''}
                maxLength={400}
              />
            </Field>
          )}
          {form.ai_provider !== 'none' && (
            <p className="text-[13px] leading-relaxed text-faint">
              Ao usar a revisão ou o chat, trechos do repositório são enviados ao provedor escolhido. Segredos
              detectados são mascarados antes.
            </p>
          )}
        </div>
      </Panel>
      <Panel title="Busca no código">
        <div className="space-y-4">
          <Field
            label="Embeddings"
            hint="A troca vale a partir da próxima análise. O modo local compara termos, não significados, e nada sai do servidor."
          >
            <Select
              value={form.embedding_provider}
              onChange={(e) => set('embedding_provider', e.target.value as Settings['embedding_provider'])}
            >
              <option value="local">Local</option>
              <option value="openai_compatible">Compatível com a API da OpenAI</option>
            </Select>
          </Field>
          {form.embedding_provider === 'openai_compatible' && (
            <Field label="Modelo de embeddings">
              <Input
                value={form.embedding_model}
                onChange={(e) => set('embedding_model', e.target.value)}
                required
                maxLength={120}
              />
            </Field>
          )}
        </div>
      </Panel>
      <Panel title="Preferências de análise">
        <label className="flex cursor-pointer items-start gap-3 text-sm">
          <input
            type="checkbox"
            className="mt-0.5 size-4 accent-[var(--violet-fill)]"
            checked={form.hide_info}
            onChange={(e) => set('hide_info', e.target.checked)}
          />
          <span>
            Ocultar achados informativos
            <span className="mt-0.5 block text-[13px] text-faint">
              Eles seguem na nota e aparecem se você filtrar por severidade.
            </span>
          </span>
        </label>
      </Panel>
      {save.isError && <FormError>{save.error.message}</FormError>}
      {test.isError && <FormError>{test.error.message}</FormError>}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending && <Loader2 className="animate-spin" />} Salvar
        </Button>
        {saved.ai_available && (
          <Button variant="outline" disabled={test.isPending} onClick={() => test.mutate()}>
            {test.isPending && <Loader2 className="animate-spin" />} Testar provedor salvo
          </Button>
        )}
        {saved.has_api_key && (
          <Button variant="danger" disabled={save.isPending} onClick={() => save.mutate({ ai_api_key: '' })}>
            Remover chave
          </Button>
        )}
        <span role="status" className="flex items-center gap-2 text-sm text-soft">
          {(save.isSuccess || test.isSuccess) && <CheckCircle2 className="size-4 text-good" />}
          {test.isSuccess ? `${test.data.model} respondeu` : save.isSuccess && 'Configurações salvas'}
        </span>
      </div>
    </form>
  )
}

function PasswordForm() {
  const [form, setForm] = useState({ current_password: '', new_password: '' })
  const change = useMutation({
    mutationFn: () => api.changePassword(form),
    onSuccess: () => setForm({ current_password: '', new_password: '' }),
  })
  const bind = (name: keyof typeof form) => ({
    type: 'password',
    required: true,
    maxLength: 128,
    value: form[name],
    onChange: (e: { target: { value: string } }) => {
      setForm({ ...form, [name]: e.target.value })
      change.reset()
    },
  })
  return (
    <form
      className="mt-5 space-y-4 border-t pt-5"
      onSubmit={(e: FormEvent) => {
        e.preventDefault()
        change.mutate()
      }}
    >
      <Field label="Senha atual">
        <Input {...bind('current_password')} autoComplete="current-password" />
      </Field>
      <Field label="Nova senha" hint="Ao menos 10 caracteres. Os outros aparelhos serão desconectados.">
        <Input {...bind('new_password')} autoComplete="new-password" minLength={10} />
      </Field>
      {change.isError && <FormError>{change.error.message}</FormError>}
      <Button type="submit" variant="outline" disabled={change.isPending}>
        {change.isPending && <Loader2 className="animate-spin" />} Trocar senha
      </Button>
      <p role="status" className="text-sm text-soft">
        {change.isSuccess && 'Senha trocada'}
      </p>
    </form>
  )
}

export default function SettingsPage() {
  const query = useSettings()
  const me = useMe()
  const meta = useMeta()
  if (query.isPending) return <PageSkeleton />
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />
  const { usage } = query.data
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Configurações</h1>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_300px]">
        <SettingsForm saved={query.data} />
        <div className="space-y-6">
          <Panel title="Conta">
            <p className="font-medium">{me.data?.name}</p>
            <p className="truncate text-sm text-soft">{me.data?.email}</p>
            <PasswordForm />
          </Panel>
          <Panel title="Uso de IA">
            <dl className="space-y-2 text-sm">
              {(
                [
                  ['Revisões', usage.reviews],
                  ['Respostas no chat', usage.chat_answers],
                  ['Tokens de entrada', usage.input_tokens],
                  ['Tokens de saída', usage.output_tokens],
                ] as const
              ).map(([label, value]) => (
                <div key={label} className="flex justify-between gap-3">
                  <dt className="text-soft">{label}</dt>
                  <dd className="font-medium tabular-nums">{number(value)}</dd>
                </div>
              ))}
            </dl>
          </Panel>
          {meta.data && (
            <p className="px-1 text-[13px] text-faint">
              CodeSense {meta.data.version}, motor {meta.data.engine_version}
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
