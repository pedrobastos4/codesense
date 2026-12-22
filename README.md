# CodeSense

**Quão saudável é este código, e o que melhorar primeiro?**

O CodeSense lê um repositório inteiro, dá uma nota de 0 a 100 que você consegue conferir e aponta, linha por linha, onde estão os problemas. Funciona sem IA; com um provedor configurado, também explica os achados e responde perguntas citando os arquivos.

![Visão geral da análise do Flask, com nota 86, espectro de arquivos e composição da nota](docs/images/visao-geral.png)

## Funcionalidades

- **Análise de repositórios** do GitHub ou enviados em `.zip`. Nada do projeto analisado é executado ou instalado.
- **Quality Score** aberto: seis categorias, pesos visíveis, quanto cada uma tira da nota e evolução entre análises.
- **Achados com evidência**: arquivo, linha, trecho, severidade, confiança e a ferramenta que detectou.
- **Falhas conhecidas em dependências**, pelo OSV.dev. Opcional e desligado por padrão.
- **Mapa da arquitetura** a partir dos imports, com ciclos, módulos centrais e filtros.
- **Revisão com IA** sobre os achados comprovados. Itens que citam evidências inexistentes são descartados.
- **Chat com o código** que cita as fontes e avisa quando não encontra evidência.
- **Relatórios** em PDF e JSON.

| Achados | Arquitetura |
| --- | --- |
| ![Lista de achados com filtros e trecho de código](docs/images/achados.png) | ![Grafo de dependências com um ciclo destacado](docs/images/arquitetura.png) |

| Chat | Página inicial |
| --- | --- |
| ![Chat mostrando trechos encontrados no código](docs/images/chat.png) | ![Página inicial com o espectro do próprio CodeSense](docs/images/inicio.png) |

As capturas mostram uma análise real de [pallets/flask](https://github.com/pallets/flask). A página inicial usa a análise do próprio CodeSense.

## Começar

Você precisa do Docker com Compose 2.

```bash
cp .env.example .env    # preencha CODESENSE_SECRET_KEY e POSTGRES_PASSWORD
docker compose up -d --build --wait api worker web
```

Abra <http://localhost:8080> e crie sua conta. Detalhes, variáveis e solução de problemas estão no [guia de instalação](docs/instalacao.md).

Para usar IA, abra **Configurações** na interface ou defina `CODESENSE_AI_PROVIDER` no `.env`. Trechos do código só são enviados ao provedor quando você pede uma revisão ou faz uma pergunta. Veja [integração de IA](docs/integracao-ia.md).

## Linguagens

| | Python | JavaScript e TypeScript | Outras |
| --- | --- | --- | --- |
| Métricas, duplicação, arquitetura | sim | sim | não |
| Segurança | sim | sim | só credenciais |
| Lint | sim | não | não |

## Tecnologias

- **Backend:** Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, PostgreSQL, Redis, Celery
- **Análise:** Tree-sitter, Radon, Ruff, Semgrep, GitPython
- **IA:** Anthropic ou qualquer API compatível com a da OpenAI
- **Interface:** React, TypeScript, Vite, Tailwind, componentes no estilo shadcn/ui, React Flow, Recharts, TanStack Query
- **Operação:** Docker Compose, GitHub Actions

## Testes

```bash
cd backend && ruff check . && mypy app && pytest
cd frontend && npm run lint && npm test && npm run build && npm run e2e
```

A preparação do ambiente está no [guia de desenvolvimento](docs/desenvolvimento.md).

## Documentação

[Instalação](docs/instalacao.md) · [Arquitetura](docs/arquitetura.md) · [Motor de análise e nota](docs/motor-de-analise.md) · [Integração de IA](docs/integracao-ia.md) · [API](docs/api.md) · [Desenvolvimento](docs/desenvolvimento.md) · [Limitações](docs/limitacoes.md) · [Como contribuir](CONTRIBUTING.md)

## Limitações principais

- Repositórios privados só por `.zip`.
- A revisão e a resposta redigida do chat foram testadas com um provedor simulado, ainda não com um real.
- Análise estática não substitui revisão humana nem auditoria de segurança.

A [lista completa](docs/limitacoes.md) está na documentação.

## Próximos passos

- Repositórios privados por GitHub App
- Análise a cada push e comentários em pull requests
- Lint para JavaScript e TypeScript com configuração própria
- Equipes e recuperação de senha por e-mail

O andamento está em [TASKS.md](TASKS.md).
