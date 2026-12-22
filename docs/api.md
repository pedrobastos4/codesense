# API

Base: `/api/v1`. Fora de produção, a documentação interativa fica em `/api/docs`.

## Autenticação

A sessão usa um cookie `HttpOnly`, criado por `register` ou `login`. Toda requisição que altera dados precisa do cabeçalho `X-CodeSense-Client: web`, que impede formulários de outros sites.

```bash
curl -c cookies.txt -H "X-CodeSense-Client: web" -H "Content-Type: application/json" \
  -d '{"email":"voce@example.com","password":"sua-senha"}' \
  http://localhost:8080/api/v1/auth/login

curl -b cookies.txt http://localhost:8080/api/v1/repositories
```

## Rotas

| Método | Caminho | Função |
| --- | --- | --- |
| POST | `/auth/register`, `/auth/login`, `/auth/logout` | Conta e sessão |
| GET | `/auth/me` | Pessoa autenticada |
| POST | `/auth/password` | Troca a senha e encerra as outras sessões |
| GET | `/dashboard` | Resumo dos repositórios |
| GET, POST | `/repositories` | Lista; adiciona do GitHub ou de pasta autorizada e já analisa |
| POST | `/repositories/upload` | Envia um `.zip` no campo `file` |
| GET, DELETE | `/repositories/{id}` | Consulta; exclui com todo o histórico |
| GET, POST | `/repositories/{id}/analyses` | Histórico; inicia nova análise (202) |
| GET | `/analyses/{id}` | Estado, progresso, métricas e nota |
| GET | `/analyses/{id}/issues` | Achados, com filtros |
| GET | `/analyses/{id}/files` | Arquivos e métricas |
| GET | `/analyses/{id}/functions` | Funções por `complexity`, `length` ou `nesting` |
| GET | `/analyses/{id}/architecture` | Módulos, dependências e ciclos |
| GET, POST | `/analyses/{id}/review` | Consulta ou gera a revisão com IA (202) |
| GET | `/analyses/{id}/report?format=pdf` | Relatório em `pdf` ou `json` |
| GET, POST | `/repositories/{id}/conversations` | Conversas |
| GET, DELETE | `/conversations/{id}` | Mensagens; exclui |
| POST | `/conversations/{id}/messages` | Pergunta: `{"content": "…"}` |
| GET, PUT | `/settings` | Preferências de IA. A chave nunca é devolvida |
| POST | `/settings/test-ai` | Testa o provedor |
| GET | `/meta` | Versão, limites e fórmula da nota (pública) |

`GET /api/health`, fora da base, confere a API e o banco.

### Filtros de achados

`severity`, `category`, `confidence` e `tool` aceitam repetição (`?severity=high&severity=medium`). Também há `rule`, `path`, `search`, `only_new`, `hide_tests`, `page` e `page_size`.

## Análise assíncrona

`POST …/analyses` devolve a análise com `status: "queued"`. Consulte `GET /analyses/{id}` até `completed` ou `failed`. Enquanto isso, `stage` e `progress` informam o andamento.

## Erros

```json
{ "error": { "code": "invalid_request", "message": "Nome de branch inválido." } }
```

| Status | Código | Quando |
| --- | --- | --- |
| 400 | `invalid_request` | Regra de negócio não atendida |
| 401 | `unauthorized` | Sem sessão ou sessão vencida |
| 403 | `forbidden` | Falta o cabeçalho ou a permissão |
| 404 | `not_found` | Não existe ou é de outra pessoa |
| 409 | `conflict`, `ai_not_configured` | Análise em andamento; sem provedor de IA |
| 411 | `length_required` | Envio sem `Content-Length` |
| 413 | `too_large` | Arquivo ou projeto acima do limite |
| 422 | `validation_error` | Campo inválido; detalhes em `fields` |
| 429 | `rate_limited` | Limite de uso, com `Retry-After` |
| 500 | `internal_error` | Falha inesperada; traz `request_id` |
| 502 | `ai_failed` | O provedor de IA falhou |
