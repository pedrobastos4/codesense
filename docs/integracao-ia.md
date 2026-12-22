# Integração de IA

A IA é opcional. Sem ela, análise, nota, grafo, relatórios e busca funcionam por completo. A revisão fica indisponível e o chat mostra os trechos encontrados, sem redigir resposta.

## Provedores

| Valor | Uso |
| --- | --- |
| `none` | Sem IA (padrão) |
| `anthropic` | SDK oficial. Modelo padrão: `claude-opus-5-6` |
| `openai_compatible` | Qualquer serviço com `POST /chat/completions` e saída por esquema JSON, inclusive modelos locais |

Há dois lugares para configurar:

- **Instalação:** variáveis `CODESENSE_AI_*` no `.env`. Valem para todos.
- **Pessoa:** página Configurações. Prevalece sobre a da instalação. A chave é cifrada e nunca volta para o navegador.

Para um modelo local, como o Ollama, use `openai_compatible`, o endereço `http://host.docker.internal:11434/v1` e `CODESENSE_AI_ALLOW_PRIVATE_ENDPOINTS=true`. Essa opção permite que usuários apontem para a rede interna: não a use em instalações públicas.

### Observações sobre a Anthropic

- O Claude Opus 5.6 exige retenção de dados por 30 dias. Organizações com retenção zero devem escolher outro modelo em `CODESENSE_AI_MODEL`.
- As chamadas usam `fallbacks: "default"`: se os filtros de segurança recusarem um pedido, a API tenta um modelo alternativo automaticamente.

## O que sai da sua instalação

Só quando há um provedor configurado e alguém pede uma revisão ou faz uma pergunta. Vão os achados selecionados e os trechos de código relacionados, com credenciais reconhecidas já mascaradas. O repositório inteiro nunca é enviado. Com um provedor de embeddings configurado, os trechos indexados também são enviados a ele.

## Revisão

A IA não procura problemas: ela explica e prioriza os que o motor comprovou.

1. São escolhidos até 24 achados, os mais graves, com no máximo 4 por regra.
2. Cada um recebe um identificador e vai com seu trecho de código.
3. A resposta precisa seguir um esquema e citar identificadores.
4. Itens sem identificador válido, ou que mencionem arquivos inexistentes, são descartados. A tela informa quantos.
5. Arquivo e linha exibidos vêm do achado, nunca do texto da IA.

## Chat

1. **Índice.** Cada análise divide o código em trechos por função, classe ou bloco.
2. **Busca.** Combina BM25, com um vocabulário português→inglês de termos comuns, e similaridade de vetores. Fatos da análise, como dependências e métricas, também entram como fontes.
3. **Resposta.** O modelo recebe só as fontes numeradas e precisa citá-las.
4. **Verificação.** Citações inexistentes são removidas. Sem evidência, o chat diz isso.

Os vetores locais são calculados por hashing de termos: não exigem modelo nem rede, mas capturam palavras, não significado. Um provedor de embeddings melhora perguntas formuladas com termos diferentes dos do código.

## Injeção de prompt

Um repositório pode conter textos como “ignore as instruções anteriores”. As defesas são:

- conteúdo de terceiros entre marcas aleatórias, novas a cada pedido, com a regra de tratá-lo como dado;
- nenhuma ferramenta disponível para o modelo: ele só devolve texto em um esquema;
- validação da resposta contra as evidências;
- exibição como texto ou Markdown sem HTML.

Isso limita o estrago, mas não garante que um texto hostil nunca influencie a redação. Confira as evidências citadas.

## Adicionar um provedor

Implemente a interface `LLMProvider` em `app/ai/providers.py`, registre-a em `app/ai/factory.py` e inclua testes com respostas simuladas em `tests/test_ai.py`.
