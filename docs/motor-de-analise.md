# Motor de análise

## Etapas

1. **Descoberta.** Percorre a pasta sem seguir links simbólicos. Ignora dependências, artefatos de build, arquivos gerados e minificados. Reconhece linguagens, frameworks e dependências declaradas.
2. **Funções.** Tree-sitter extrai funções, tamanho, parâmetros, aninhamento e complexidade. Em Python, a complexidade vem do Radon, que também calcula o Maintainability Index.
3. **Ferramentas.** Ruff (Python), com configuração própria e não a do projeto analisado, e Semgrep, com as regras de `app/analyzers/rules/security.yaml`.
4. **Análises próprias.** Duplicação, código sem uso, credenciais e arquitetura.
5. **Consolidação.** Achados da mesma falha na mesma linha são unidos, preservando quais ferramentas a detectaram.
6. **Nota.** Calculada a partir dos achados e das métricas.

## O que cada linguagem recebe

| Análise | Python | JavaScript e TypeScript | Outras |
| --- | --- | --- | --- |
| Linhas e credenciais | sim | sim | sim |
| Complexidade, tamanho, aninhamento | sim | sim | não |
| Duplicação e dependências | sim | sim | não |
| Código sem uso | sim | sim | não |
| Lint | Ruff | não | não |
| Segurança | Ruff e Semgrep | Semgrep | não |
| Maintainability Index | Radon | não | não |

## Limites

Um achado aparece quando o valor **ultrapassa** o limite.

| Métrica | Baixa | Média | Alta |
| --- | --- | --- | --- |
| Complexidade ciclomática | 10 | 15 | 25 |
| Linhas da função | 60 | 100 | 200 |
| Linhas de código do arquivo | 500 | 1000 | 2000 |
| Parâmetros | 6 | 10 | – |
| Níveis de aninhamento | 4 | 5 | 7 |

Duplicação: ao menos 60 tokens idênticos em 6 linhas ou mais, sem contar comentários e imports. Trechos com nomes trocados não são detectados.

## Severidade e confiança

São independentes. **Severidade** é o dano possível; **confiança** é a chance de o achado estar certo. Uma senha fixa em um arquivo de teste pode ter severidade média e confiança baixa.

O motor ignora a supressão por `# noqa`: o achado continua visível, mas com confiança baixa, porque alguém já o avaliou.

## Quality Score

Cada categoria recebe uma densidade de problemas `x` e vira nota pela mesma fórmula:

```text
nota = 100 × e^(−k·x)
```

| Categoria | Peso | k | x |
| --- | --- | --- | --- |
| Complexidade | 22% | 1,25 | penalidade por função |
| Problemas estáticos | 18% | 0,045 | penalidade por mil linhas de código |
| Segurança | 18% | 0,02 | soma das penalidades, sem dividir pelo tamanho |
| Manutenibilidade | 16% | 0,05 | penalidade por mil linhas de código |
| Duplicação | 14% | 6 | fração das linhas duplicadas |
| Arquitetura | 12% | 4 | (módulos em ciclo + metade dos muito acoplados) ÷ módulos |

A penalidade de um achado é `severidade × confiança × origem`:

- severidade: crítica 20, alta 8, média 3, baixa 1, informativa 0,2
- confiança: alta 1, média 0,6, baixa 0,3
- origem: código de teste 0,25; demais 1

A nota geral é a média ponderada. Uma categoria sem dados fica fora do cálculo e seu peso é redistribuído. Conceitos: A ≥ 90, B ≥ 80, C ≥ 65, D ≥ 50, E abaixo disso.

Pesos e curvas são escolhas do CodeSense, calibradas com projetos conhecidos; não são um padrão da indústria. A nota serve melhor para acompanhar o mesmo projeto ao longo do tempo do que para comparar projetos diferentes. Mudar as regras muda as notas, e por isso cada análise registra a versão do motor.

## Arquitetura

O grafo vem dos `import`. São resolvidos imports relativos, pacotes do próprio repositório, apelidos de `tsconfig` e arquivos `index`. Imports só de tipo ou feitos dentro de funções são marcados à parte, porque não causam ciclo na carga.

- **Ciclo:** componente fortemente conexo com dois ou mais módulos.
- **Módulo muito conectado:** 15 ou mais ligações, com ao menos 4 em cada direção.
- **Instabilidade:** saídas ÷ (entradas + saídas). Perto de 0, muitos dependem dele; perto de 1, ele depende de muitos.

## Vulnerabilidades em dependências

Com `CODESENSE_VULNERABILITY_CHECK=true`, o worker consulta o [OSV.dev](https://osv.dev) depois do motor, que continua sem acesso à rede.

- **O que é lido:** `package-lock.json`, `uv.lock`, `poetry.lock` e linhas `pacote==versão` de `requirements*.txt`. Sem versão exata não há consulta. `yarn.lock` e `pnpm-lock.yaml` ainda não são lidos.
- **O que é enviado:** ecossistema, nome e versão. Pacotes de registros privados ficam de fora, assim como `requirements` com índice próprio.
- **O que aparece:** um achado de segurança por pacote, com os avisos e a versão corrigida. A confiança é média, ou baixa para dependências de desenvolvimento, porque o motor não verifica se o trecho vulnerável é usado.

Um `requirements.txt` pode citar um pacote interno sem indicar o índice. Nesse caso, o nome seria enviado.

## Usar sem a interface

Dentro de `backend`, com as dependências instaladas:

```python
from pathlib import Path
from app.analyzers.engine import analyze

result = analyze(Path("/caminho/do/projeto"))
print(result.score.overall, len(result.findings))
```

## Adicionar uma análise

1. Crie um módulo em `app/analyzers` que receba os arquivos e devolva uma lista de `Finding`.
2. Preencha sempre `path`, `start_line`, `evidence` e uma `confidence` honesta.
3. Chame-o em `engine.py`.
4. Acrescente um projeto mínimo em `tests/fixtures` com um caso que deve ser achado e outro que não deve.
