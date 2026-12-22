# CodeSense

[![CI](https://github.com/pedrobastos4/codesense/actions/workflows/ci.yml/badge.svg)](https://github.com/pedrobastos4/codesense/actions/workflows/ci.yml)

**Quão saudável é este código, e o que melhorar primeiro?**

O CodeSense lê um repositório inteiro, dá uma nota de 0 a 100 que você consegue conferir e aponta, linha por linha, onde estão os problemas. Funciona sem IA; com um provedor configurado, também explica os achados e responde perguntas citando os arquivos.

*A web app that scores the health of a codebase from 0 to 100 and shows, line by line, what to improve first. Interface and docs are in Portuguese.*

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

### Achados com evidência

![Lista de achados com filtros e trecho de código](docs/images/achados.png)

### Mapa da arquitetura

![Grafo de dependências com um ciclo destacado](docs/images/arquitetura.png)

<details>
<summary>Mais telas: chat e página inicial</summary>

![Chat mostrando trechos encontrados no código](docs/images/chat.png)

![Página inicial com o espectro do próprio CodeSense](docs/images/inicio.png)

</details>

As capturas mostram uma análise real de [pallets/flask](https://github.com/pallets/flask). A página inicial usa a análise do próprio CodeSense.

## Como funciona

```mermaid
flowchart LR
  U[Navegador] --> A[API FastAPI]
  A --> F[Fila Redis]
  F --> W[Worker Celery]
  W --> M[Motor de análise<br/>processo isolado]
  M --> P[(PostgreSQL)]
  P --> A
  A -.opcional.-> I[Provedor de IA]
```

O worker baixa o código em uma pasta temporária, o motor o examina sem executá-lo e a pasta é apagada no fim. O motor não conhece a API nem o banco: recebe uma pasta e devolve um resultado. Mais em [arquitetura](docs/arquitetura.md).

## Decisões técnicas

- **A nota é auditável.** A fórmula, os pesos e os limites estão na interface e na [documentação](docs/motor-de-analise.md). Uma categoria sem dados sai do cálculo em vez de contar como zero ou cem.
- **A IA não inventa achados.** Ela só comenta o que as ferramentas comprovaram, e o servidor confere cada evidência citada antes de mostrar.
- **Código analisado é tratado como hostil.** Há proteção contra `.zip` malicioso, injeção de prompt e acesso à rede interna, e o motor roda com tempo e recursos limitados.
- **Memória limitada em projetos grandes.** O motor mantém só uma árvore sintática por vez. Um projeto sintético de 20 mil arquivos usou 1,5 GB, dentro do limite de 3 GB do contêiner.
- **Testes em camadas.** São 117 no backend, com PostgreSQL real, 21 na interface e 6 fluxos completos no navegador, todos no CI.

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
- **Testes:** pytest, Vitest, Playwright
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
