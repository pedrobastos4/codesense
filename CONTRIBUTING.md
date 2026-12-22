# Como contribuir

1. Abra uma issue descrevendo o problema antes de mudanças grandes.
2. Prepare o ambiente com o [guia de desenvolvimento](docs/desenvolvimento.md).
3. Faça uma mudança por pull request, com testes.
4. Rode as [verificações](docs/desenvolvimento.md#verificações). O CI executa as mesmas.
5. Atualize a documentação quando o comportamento mudar.

## O que não abrimos mão

- **Nunca execute código dos repositórios analisados**, nem instale suas dependências, nem carregue suas configurações.
- **Todo achado mostra a evidência**: arquivo, linha e trecho.
- **Resultado determinístico e texto de IA ficam separados**, no banco e na tela.
- **Nada de número inventado.** Sem dado, a interface diz que não há dado.
- **Nenhuma credencial no repositório**, nem em testes. Use valores claramente falsos.

## Regras novas do motor

Inclua um caso que deve ser detectado e um parecido que não deve. Se a regra mudar notas existentes, diga isso no pull request e aumente a versão do motor.

## Falhas de segurança

Não abra uma issue pública. Use o aviso privado de segurança do GitHub (aba *Security*).
