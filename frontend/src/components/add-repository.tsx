import { useMutation, useQueryClient } from '@tanstack/react-query'
import { FileArchive, FolderOpen, GitBranch, Loader2 } from 'lucide-react'
import { Tabs } from 'radix-ui'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { api } from '@/lib/api'
import { bytes } from '@/lib/format'
import { useMeta } from '@/lib/queries'
import { Button } from './ui/button'
import { Dialog } from './ui/dialog'
import { Field, FormError, Input } from './ui/form'

const tab =
  'flex flex-1 items-center justify-center gap-2 rounded-md px-3 py-2 text-sm text-soft data-[state=active]:bg-surface data-[state=active]:font-medium data-[state=active]:text-ink [&_svg]:size-4'

export function AddRepository({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const [source, setSource] = useState('github')
  const [url, setUrl] = useState('')
  const [path, setPath] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const meta = useMeta()
  const client = useQueryClient()
  const navigate = useNavigate()
  const add = useMutation({
    mutationFn: () => {
      if (source === 'upload' && file) return api.uploadRepository(file)
      return api.addRepository(
        source === 'local' ? { source_type: 'local', path } : { source_type: 'github', url },
      )
    },
    onSuccess: (repository) => {
      client.setQueryData(['repository', repository.id], repository)
      void client.invalidateQueries({ queryKey: ['repositories'] })
      void client.invalidateQueries({ queryKey: ['dashboard'] })
      setUrl('')
      setPath('')
      setFile(null)
      onOpenChange(false)
      navigate(`/repositorios/${repository.id}`)
    },
  })
  const limit = meta.data?.max_upload_bytes
  const tooLarge = file && limit ? file.size > limit : false
  const ready = source === 'github' ? url.trim() : source === 'local' ? path.trim() : file && !tooLarge
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (ready) add.mutate()
  }
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Adicionar repositório"
      description="O código é lido, nunca executado, e a cópia é apagada quando a análise termina."
    >
      <form onSubmit={submit} className="space-y-5">
        <Tabs.Root
          value={source}
          onValueChange={(value) => {
            setSource(value)
            add.reset()
          }}
        >
          <Tabs.List aria-label="Origem do código" className="mb-5 flex rounded-lg bg-raised p-1">
            <Tabs.Trigger value="github" className={tab}>
              <GitBranch /> GitHub
            </Tabs.Trigger>
            <Tabs.Trigger value="upload" className={tab}>
              <FileArchive /> Arquivo .zip
            </Tabs.Trigger>
            {meta.data?.local_import_enabled && (
              <Tabs.Trigger value="local" className={tab}>
                <FolderOpen /> Pasta
              </Tabs.Trigger>
            )}
          </Tabs.List>
          <Tabs.Content value="github">
            <Field
              label="Endereço do repositório"
              hint="Somente repositórios públicos. Para outra branch, use o endereço com /tree/nome."
            >
              <Input
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://github.com/dono/projeto"
                autoFocus
              />
            </Field>
          </Tabs.Content>
          <Tabs.Content value="upload">
            <Field
              label="Projeto compactado"
              hint={limit && `Até ${bytes(limit)}. Deixe de fora node_modules e ambientes virtuais.`}
              error={
                tooLarge ? `O arquivo tem ${bytes(file!.size)} e o limite é ${bytes(limit!)}.` : undefined
              }
            >
              <Input
                type="file"
                accept=".zip,application/zip"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="pt-2 file:mr-3 file:font-medium file:text-violet-ink"
              />
            </Field>
          </Tabs.Content>
          <Tabs.Content value="local">
            <Field
              label="Caminho no servidor"
              hint="Dentro de uma das pastas liberadas por quem administra a instalação."
            >
              <Input value={path} onChange={(e) => setPath(e.target.value)} className="font-mono" />
            </Field>
          </Tabs.Content>
        </Tabs.Root>
        {add.isError && <FormError>{add.error.message}</FormError>}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            Cancelar
          </Button>
          <Button type="submit" disabled={!ready || add.isPending}>
            {add.isPending && <Loader2 className="animate-spin" />} Adicionar e analisar
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
