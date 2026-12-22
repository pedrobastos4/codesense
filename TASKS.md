# Tarefas

Atualizado em 22/12/2026.

## Concluídas

- [x] Estrutura, configuração, Docker Compose e migrações
- [x] Contas, sessões, proteção de rotas e limites de uso
- [x] Importação do GitHub, de `.zip` e de pasta autorizada
- [x] Motor: métricas, lint, segurança, duplicação, código sem uso, credenciais e arquitetura
- [x] Quality Score, dívida por regra e arquivo, comparação entre análises
- [x] Revisão com IA, chat com busca no código e provedores configuráveis
- [x] Relatórios PDF e JSON
- [x] Interface: início, conta, painel, visão geral, achados, arquitetura, revisão, chat e configurações
- [x] Troca de senha, com encerramento das outras sessões
- [x] Falhas conhecidas em dependências (opcional)
- [x] Conexão com o provedor de IA presa ao IP validado
- [x] Memória do motor reduzida e nota correta acima de 5 mil achados
- [x] Testes do backend, de componentes e ponta a ponta
- [x] GitHub Actions
- [x] Documentação

## Em desenvolvimento

Nada em aberto.

## Problemas encontrados

- [ ] **IA real não testada.** Revisão e chat só rodaram com respostas simuladas. Falta uma chave de API.
- [ ] **CI ainda não executado no GitHub.** Os mesmos passos foram rodados localmente, exceto os testes ponta a ponta em Linux.
- [ ] No Windows, fora do contêiner, o Semgrep foi bloqueado pelo sistema em parte dos testes e depois voltou a rodar. Quando falha, a análise segue sem ele e avisa.
- [ ] A consulta ao OSV.dev só foi testada com respostas simuladas.

## Melhorias pendentes

- [ ] Acelerar o motor em projetos com milhares de arquivos
- [ ] Ler `yarn.lock` e `pnpm-lock.yaml`
- [ ] Traduzir as mensagens originais do Ruff
- [ ] Detectar duplicação com nomes trocados
- [ ] Recuperar senha por e-mail
- [ ] Escolher a licença do projeto

## Próximas tarefas

1. Testar revisão e chat com um provedor real e ajustar os prompts
2. Repositórios privados por GitHub App
3. Análise a cada push e comentários em pull requests
4. Lint para JavaScript e TypeScript
