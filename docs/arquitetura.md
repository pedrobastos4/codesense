# Arquitetura

O CodeSense é um monólito modular: uma API, um worker e uma interface, com um motor de análise que não conhece nenhum dos três.

```mermaid
flowchart LR
  B[Navegador] --> N[nginx<br/>interface e proxy]
  N --> A[API FastAPI]
  A --> P[(PostgreSQL)]
  A --> R[(Redis<br/>fila e limites)]
  R --> W[Worker Celery]
  W --> P
  W -->|processo filho| M[Motor de análise]
  M --> T[Tree-sitter, Radon,<br/>Ruff, Semgrep]
  A -.opcional.-> L[Provedor de IA]
  W -.opcional.-> L
  W --> G[github.com]
```

## Camadas do backend

| Pasta | Papel | Pode depender de |
| --- | --- | --- |
| `app/api` | Rotas HTTP, autenticação e validação de entrada | serviços, consultas, esquemas |
| `app/schemas` | Contratos de entrada e saída (Pydantic) | – |
| `app/services` | Casos de uso: importar, analisar, revisar, conversar, relatar | consultas, motor, IA |
| `app/repositories` | Consultas ao banco, sempre filtradas pelo dono | modelos |
| `app/models` | Tabelas (SQLAlchemy 2) | – |
| `app/ai` | Provedores, prompts, embeddings e recuperação | modelos |
| `app/analyzers` | Motor. Recebe uma pasta e devolve um `AnalysisResult` | nada do restante da aplicação |
| `app/workers` | Despacho das tarefas (Celery, thread ou imediato) | serviços |

O motor é uma função pura, `analyze(pasta) -> AnalysisResult`. Isso permite testá-lo com projetos pequenos e usá-lo fora da API.

## Ciclo de uma análise

1. `POST /api/v1/repositories/{id}/analyses` cria a análise como `queued`. A linha do repositório é travada, então dois cliques não geram duas análises.
2. O worker obtém o código em uma pasta própria: clone raso do GitHub, `.zip` ou cópia de uma pasta autorizada.
3. O motor roda em um processo filho, com tempo máximo e ambiente sem as credenciais do CodeSense. O progresso é gravado por etapa e a interface o consulta.
4. Arquivos, funções, achados, dependências e trechos de código são gravados em uma transação, e os achados são comparados com os da análise anterior (novos e resolvidos).
5. A pasta de trabalho é apagada, com sucesso ou falha. Ficam no banco apenas os trechos usados por evidências e chat.

Se o worker cair, a análise deixa de bloquear o repositório depois do tempo máximo, e a próxima tentativa a marca como falha.

## Modelo de dados

- `User`, `UserSession`, `UserSettings`: conta, sessões e preferências de IA.
- `Repository`, `Analysis`: projeto e cada execução, com métricas, nota e limitações.
- `AnalyzedFile`, `FunctionMetric`, `Issue`, `Dependency`, `CodeChunk`: resultado de uma análise.
- `AIReview`, `AIRecommendation`: texto gerado por IA, sempre em tabelas separadas das dos achados.
- `Conversation`, `Message`, `Activity`: chat e linha do tempo.

## Segurança

| Risco | Tratamento |
| --- | --- |
| Código hostil no repositório | Nada é executado, importado ou instalado. Hooks, submódulos, LFS e links simbólicos são ignorados |
| `.zip` malicioso | Recusa de caminhos fora da pasta, limite de tamanho descompactado e de arquivos |
| Análise que trava | Processo filho com tempo máximo; contêiner com limites de memória, CPU e processos |
| Leitura de dados de outra pessoa | Toda consulta filtra pelo dono; recurso alheio responde 404 |
| Roubo de sessão | Cookie `HttpOnly`, `SameSite=Lax`; o banco guarda só o hash do token |
| CSRF | Cabeçalho `X-CodeSense-Client` obrigatório em escritas; sem CORS |
| Senhas | Argon2 e limite de tentativas |
| Chave de IA do usuário | Cifrada no banco, nunca devolvida pela API, descartada se o endereço do provedor mudar |
| SSRF pelo endereço de IA | Só `https` e endereços públicos, salvo liberação explícita |
| Injeção de prompt | Código delimitado por marcas aleatórias e resposta validada contra as evidências |
| Credenciais encontradas no código | Mascaradas antes de gravar, exibir ou enviar à IA |

Risco residual conhecido: o endereço de IA é validado antes da conexão, e um DNS controlado por um atacante poderia mudar de resposta entre a validação e o uso. Em instalações públicas, restrinja também a saída de rede dos contêineres.

## Decisões

- **Sessões no banco em vez de JWT.** Sair invalida a sessão na hora, sem lista de revogação.
- **Consulta periódica em vez de WebSocket.** Uma análise leva segundos; consultar a cada pouco tempo é mais simples e atravessa qualquer proxy.
- **Vetores no PostgreSQL sem pgvector.** Cada busca é limitada aos trechos de uma única análise. O cálculo exato em NumPy atende esse volume e evita uma extensão. A troca faria sentido com repositórios muito maiores.
- **Semgrep com regras próprias.** As regras acompanham o projeto, então a análise não baixa nada nem envia dados.
- **Nota por densidade.** Dividir pelo tamanho torna projetos comparáveis. Segurança é a exceção: uma falha grave não fica menor em um projeto grande.
