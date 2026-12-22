# Instalação

## Requisitos

- Docker com Compose 2.
- Cerca de 4 GB de memória livre. O worker pode usar até 3 GB em repositórios grandes.
- Acesso a `github.com` para analisar repositórios do GitHub.

## Passo a passo

1. Copie o arquivo de configuração:

   ```bash
   cp .env.example .env
   ```

2. Gere dois valores e preencha `CODESENSE_SECRET_KEY` e `POSTGRES_PASSWORD` no `.env`:

   ```bash
   docker run --rm python:3.12-slim python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

3. Suba os serviços. As migrações do banco rodam sozinhas:

   ```bash
   docker compose up -d --build --wait api worker web
   ```

4. Abra <http://localhost:8080> e crie sua conta.

Guarde o `CODESENSE_SECRET_KEY`: ele protege as chaves de IA salvas. Se mudar, elas precisam ser cadastradas de novo.

## Configuração

| Variável | Padrão | Efeito |
| --- | --- | --- |
| `CODESENSE_SECRET_KEY` | obrigatória | Cifra as chaves de IA. Mínimo de 32 caracteres |
| `POSTGRES_PASSWORD` | obrigatória | Senha do banco interno |
| `CODESENSE_PORT` | `8080` | Porta local da interface |
| `CODESENSE_COOKIE_SECURE` | `false` | Use `true` com HTTPS |
| `CODESENSE_REGISTRATION_ENABLED` | `true` | `false` impede novos cadastros |
| `CODESENSE_VULNERABILITY_CHECK` | `false` | `true` consulta o OSV.dev sobre falhas conhecidas nas dependências |
| `CODESENSE_AI_PROVIDER` | `none` | `anthropic` ou `openai_compatible` |
| `CODESENSE_AI_API_KEY`, `CODESENSE_AI_MODEL`, `CODESENSE_AI_BASE_URL` | vazio | Provedor padrão da instalação |
| `CODESENSE_AI_ALLOW_PRIVATE_ENDPOINTS` | `false` | Permite provedores na rede interna |

As seguintes existem, mas não são repassadas pelo Compose. Acrescente-as ao bloco `environment` se precisar:

| Variável | Padrão | Efeito |
| --- | --- | --- |
| `CODESENSE_LOCAL_ROOTS` | `[]` | Pastas de onde se pode importar por caminho, em JSON: `["/projetos"]`. Monte-as em `api` e `worker` |
| `CODESENSE_MAX_UPLOAD_BYTES` | 50 MB | Tamanho do `.zip`. O nginx tem limite próprio, de 51 MB |
| `CODESENSE_MAX_REPOSITORY_BYTES` | 300 MB | Tamanho do projeto descompactado |
| `CODESENSE_MAX_FILES` | 20000 | Quantidade de arquivos |
| `CODESENSE_ANALYSIS_TIMEOUT` | 900 s | Tempo máximo do motor |
| `CODESENSE_ANALYSES_KEPT_PER_REPOSITORY` | 30 | Histórico guardado por repositório |
| `CODESENSE_ANALYSES_PER_HOUR`, `CODESENSE_AI_REQUESTS_PER_HOUR` | 30, 60 | Limites por pessoa |

`CODESENSE_LOCAL_ROOTS` dá a **todos** os usuários leitura das pastas indicadas. Use só em instalação individual.

## Expor na internet

A interface escuta apenas em `127.0.0.1`. Para publicar, coloque um proxy com HTTPS na frente, defina `CODESENSE_COOKIE_SECURE=true` e considere fechar o cadastro.

O limite de tentativas usa o IP que chega ao nginx do CodeSense. Atrás de outro proxy, todos os visitantes parecem ter o mesmo IP. Configure `set_real_ip_from` em `frontend/nginx.conf` com o endereço desse proxy.

## Atualizar, copiar e restaurar

```bash
docker compose up -d --build --wait api worker web
docker compose exec -T postgres pg_dump -U codesense codesense > codesense.sql
```

Os projetos enviados em `.zip` ficam no volume `data`.

## Problemas comuns

| Sintoma | O que verificar |
| --- | --- |
| `defina CODESENSE_SECRET_KEY no .env` | O `.env` não existe ou está incompleto |
| Porta em uso | Mude `CODESENSE_PORT` |
| Análise parada em “na fila” | `docker compose ps worker` e `docker compose logs worker` |
| Login não persiste | `CODESENSE_COOKIE_SECURE=true` sem HTTPS |
| “Semgrep indisponível” | Fora do contêiner, no Windows, políticas do sistema podem bloquear o executável. Use o Docker |
