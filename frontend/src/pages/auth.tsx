import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Loader2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation } from 'react-router'
import { Logo } from '@/components/misc'
import { Button } from '@/components/ui/button'
import { Field, FormError, Input } from '@/components/ui/form'
import { api, ApiError } from '@/lib/api'
import { useMe, useMeta } from '@/lib/queries'

export function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const registering = mode === 'register'
  const [form, setForm] = useState({ name: '', email: '', password: '' })
  const me = useMe()
  const meta = useMeta()
  const client = useQueryClient()
  const target = (useLocation().state as { from?: string } | null)?.from ?? '/painel'
  const submit = useMutation({
    mutationFn: () => (registering ? api.register(form) : api.login(form)),
    onSuccess: (user) => client.setQueryData(['me'], user),
  })
  if (me.data) return <Navigate to={target} replace />

  const fieldError = (name: string) =>
    submit.error instanceof ApiError
      ? submit.error.fields.find((f) => f.field === name) && FIELD_HELP[name]
      : undefined
  const bind = (name: keyof typeof form) => ({
    name,
    value: form[name],
    onChange: (e: { target: { value: string } }) => setForm({ ...form, [name]: e.target.value }),
    required: true,
  })
  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    submit.mutate()
  }
  const closed = registering && meta.data?.registration_enabled === false
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-sm flex-col px-5 py-8 sm:py-16">
      <Logo />
      <h1 className="mt-14 text-2xl font-semibold">{registering ? 'Criar conta' : 'Entrar'}</h1>
      {closed ? (
        <p className="mt-3 text-soft">
          O cadastro está desativado nesta instalação. Peça acesso a quem a administra.
        </p>
      ) : (
        <form onSubmit={onSubmit} className="mt-6 space-y-4">
          {registering && (
            <Field label="Nome" error={fieldError('name')}>
              <Input {...bind('name')} autoComplete="name" maxLength={120} />
            </Field>
          )}
          <Field label="E-mail" error={fieldError('email')}>
            <Input {...bind('email')} type="email" autoComplete="email" />
          </Field>
          <Field
            label="Senha"
            hint={registering ? 'Ao menos 10 caracteres.' : undefined}
            error={fieldError('password')}
          >
            <Input
              {...bind('password')}
              type="password"
              minLength={registering ? 10 : 1}
              maxLength={128}
              autoComplete={registering ? 'new-password' : 'current-password'}
            />
          </Field>
          {submit.isError && <FormError>{submit.error.message}</FormError>}
          <Button type="submit" className="w-full" disabled={submit.isPending}>
            {submit.isPending && <Loader2 className="animate-spin" />}
            {registering ? 'Criar conta' : 'Entrar'}
          </Button>
        </form>
      )}
      <p className="mt-6 text-sm text-soft">
        {registering ? 'Já tem conta? ' : 'Ainda não tem conta? '}
        <Link
          to={registering ? '/entrar' : '/cadastro'}
          state={{ from: target }}
          className="font-medium text-violet-ink hover:underline"
        >
          {registering ? 'Entrar' : 'Criar conta'}
        </Link>
      </p>
    </main>
  )
}

const FIELD_HELP: Record<string, string> = {
  name: 'Informe seu nome.',
  email: 'Informe um e-mail válido.',
  password: 'A senha precisa ter entre 10 e 128 caracteres.',
}
