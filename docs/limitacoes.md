# Limitações conhecidas

## Análise

- Complexidade, duplicação, arquitetura e código sem uso cobrem só Python, JavaScript e TypeScript. Outras linguagens têm contagem de linhas e busca de credenciais.
- Não há lint para JavaScript e TypeScript. Rodar o ESLint do projeto exigiria executar código dele.
- A duplicação encontra cópias exatas de tokens, não trechos parecidos.
- Imports dinâmicos, injeção de dependência e reflexão não aparecem no grafo.
- “Código sem uso” é uma busca por nome: pode errar com plugins e bibliotecas consumidas de fora.
- As regras de segurança são poucas e escolhidas a dedo, sem rastrear dados entre funções. Ausência de achados não significa ausência de falhas.
- Dependências externas são listadas, mas não verificadas contra bases de vulnerabilidades.
- Mensagens originais do Ruff aparecem em inglês.
- O histórico de commits não é analisado.

## Produto

- Repositórios privados do GitHub não são aceitos. Baixe o `.zip` e envie-o.
- Só GitHub. GitLab e Bitbucket entram por `.zip`.
- Não há equipes, permissões compartilhadas, recuperação de senha, confirmação de e-mail nem troca de senha pela interface.
- Não há análise automática a cada push nem comentários em pull requests.
- O PDF traz os 60 achados mais graves; o JSON traz todos.
- A interface existe só em português.

## Inteligência artificial

- **Ainda não testada com um provedor real.** Os testes usam respostas simuladas e um servidor falso compatível com o protocolo.
- Revisão e chat podem errar mesmo citando evidências válidas. A verificação confirma que arquivos e fontes existem, não que o raciocínio está certo.
- A busca local compara palavras. Perguntas com termos muito diferentes dos do código podem não encontrar nada.

## Operação

- O endereço do provedor de IA é validado antes da conexão, mas não fixado a um IP. Veja o [risco residual](arquitetura.md#segurança).
- Os limites de tamanho e o desempenho não foram medidos com repositórios próximos do máximo permitido.
- No Windows, fora do contêiner, políticas do sistema podem bloquear o Semgrep. A análise segue sem ele e registra a ausência.
