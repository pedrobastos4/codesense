# Guia de desenvolvimento

## Ambiente

Backend, com Python 3.12:

```bash
cd backend
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

Sem configuração, o backend usa SQLite em `backend/data` e executa as análises em uma thread. Não precisa de PostgreSQL, Redis nem Celery.

Interface, com Node 24:

```bash
cd frontend
npm ci
npm run dev                   # http://localhost:5173, com proxy para a porta 8000
```

Para desenvolver com os serviços de produção, crie o `.env` ([instalação](instalacao.md)) e use:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d api worker
```

A API recarrega sozinha. O worker não: `docker compose restart worker`.

## Verificações

| Onde | Comando | O que faz |
| --- | --- | --- |
| `backend` | `ruff check . && ruff format --check .` | Lint e formatação |
| `backend` | `mypy app` | Tipos |
| `backend` | `pytest` | Motor, API, autenticação, segurança e IA simulada |
| `backend` | `alembic check` | Modelos e migrações iguais |
| `frontend` | `npm run lint && npm run format:check` | Lint e formatação |
| `frontend` | `npm test` | Funções e componentes |
| `frontend` | `npm run build` | Tipos e compilação |
| `frontend` | `npm run e2e` | Fluxos completos no navegador |

Os testes ponta a ponta sobem banco, API, interface e um provedor de IA falso, todos temporários. Precisam de:

- `CODESENSE_PYTHON`: caminho do Python com o backend instalado (padrão: `python`);
- um navegador: `npx playwright install chromium`, ou `PLAYWRIGHT_CHANNEL=chrome` para usar o Chrome instalado.

Para testar com PostgreSQL, defina `CODESENSE_DATABASE_URL`. **Os testes apagam as tabelas do banco indicado**: use um banco só para isso.

Sem o Semgrep disponível, os testes que dependem dele são pulados. O mesmo vale para links simbólicos no Windows sem privilégio. O CI, em Linux, executa todos.

## Convenções

- Identificadores em inglês; textos para pessoas e documentação em português.
- Rotas só traduzem HTTP. Regras ficam em `services`, consultas em `repositories`.
- Toda consulta a dado de usuário recebe o dono.
- `app/analyzers` não importa nada da API nem do banco.
- Erros previstos usam `AppError`, com mensagem que diga o que fazer.
- Os tipos de `frontend/src/lib/types.ts` acompanham `backend/app/schemas/api.py`.

## Tarefas comuns

**Mudar o banco:** altere `app/models/entities.py`, rode `alembic revision --autogenerate -m "descrição"` e revise o arquivo gerado.

**Regenerar a demonstração da página inicial:** ela mostra a análise real do próprio CodeSense. Na raiz:

```bash
PYTHONPATH=backend python backend/scripts/export_demo.py . frontend/src/demo/codesense.json
```

**Regenerar as capturas do README**, com a instalação no ar:

```bash
cd frontend && node scripts/screenshots.mjs http://127.0.0.1:8080
```
